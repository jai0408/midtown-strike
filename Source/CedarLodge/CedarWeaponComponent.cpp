#include "CedarWeaponComponent.h"

#include "Camera/CameraComponent.h"
#include "CedarAudioSubsystem.h"
#include "CedarCharacter.h"
#include "CedarTDMGameMode.h"
#include "Components/LineBatchComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"

namespace
{
	const FName HandRSocket(TEXT("hand_r"));
	const FName HandLSocket(TEXT("hand_l"));
	const FName HeadshotBone(TEXT("head"));
	constexpr float KnifeRadiusCm = 30.f;
	constexpr float GunMeshScale = 1.f;     // the glTF importer already converts metres to centimetres
	constexpr float CrouchSpreadScale = 0.75f;
	constexpr float ProneSpreadScale = 0.45f;
	constexpr float ProneAdsSpreadScale = 0.65f;
	constexpr float ProneRecoilScale = 0.60f;
	constexpr float KickRecoverySpeed = 35.f;
	constexpr float FpsAdsInterpSpeed = 14.f;
	constexpr float ReloadDipPitchDeg = -20.f;
	constexpr float MovingReloadTiltDeg = -18.f;
	constexpr float KnifeSlashDurationS = 0.30f;
	constexpr float MaxShotFxDistSq = 4000.f * 4000.f;
	constexpr float MinTwoHandDistCm = 14.f;
	constexpr float MaxTwoHandDistCm = 62.f;
	constexpr float MinTwoHandAimDot = 0.35f;

	// Muzzle distances along weapon +X (matches SourceAssets/weapons/weapons_manifest.json).
	constexpr float MuzzleLengthsCm[] = { 57.6f, 15.6f, 74.4f, 24.6f };
	constexpr float ShotKickCm[] = { 3.8f, 4.8f, 9.0f, 0.f };

	// Calibrated 3P grip shifts along weapon (Fwd, Right, Up) so hand_r palm meets the grip and +X aims cleanly through hand_l.
	const FVector GripPivotOffsets[] = {
		FVector(8.5f, 0.f, -2.8f),    // Rifle: seat pistol grip inside hand_r while hand_l cradles handguard
		FVector(5.0f, -1.0f, -1.5f),  // Pistol: grip seated in the clasped hands, slide just above the fingers
		FVector(11.5f, 0.f, -2.0f),   // Sniper: center thumbhole grip in hand_r
		FVector(2.0f, 0.f, 1.0f)      // Knife
	};
	// Net height offset between hand_r-adjusted weapon origin and hand_l-cradled handguard.
	constexpr float ForendHeightOffsetsCm[] = { 1.2f, 0.f, 1.5f, 0.f };

	// First-person viewmodel offsets & subtle convergence rotations relative to FirstPersonCamera.
	const FVector FpsHipOffsets[] = {
		FVector(49.f, 16.5f, -15.5f),   // Rifle
		FVector(36.f, 13.5f, -12.5f),   // Pistol
		FVector(55.f, 17.5f, -15.5f),   // Sniper
		FVector(35.f, 15.0f, -13.5f)    // Knife
	};
	const FVector FpsAdsOffsets[] = {
		FVector(52.f, 1.0f, -13.2f),
		FVector(33.f, 0.f, -9.2f),
		FVector(48.f, 0.f, -11.2f),
		FVector(35.f, 15.f, -13.5f)
	};
	const FRotator FpsHipRotations[] = {
		FRotator(0.5f, -2.2f, 0.f),    // Rifle: subtle inward cant toward reticle
		FRotator(0.5f, -1.8f, 0.f),    // Pistol
		FRotator(0.4f, -1.8f, 0.f),    // Sniper
		FRotator(8.f, -12.f, -14.f)    // Knife
	};
}

UCedarWeaponComponent::UCedarWeaponComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
}

ACedarCharacter* UCedarWeaponComponent::GetCedarOwner() const
{
	return Cast<ACedarCharacter>(GetOwner());
}

void UCedarWeaponComponent::InitLoadout(const TArray<UStaticMesh*>& WeaponMeshes)
{
	ACedarCharacter* Owner = GetCedarOwner();
	if (Owner == nullptr)
	{
		return;
	}
	bAttachedToFpsCamera = false;
	for (int32 i = 0; i < WeaponMeshes.Num() && i < static_cast<int32>(ECedarWeapon::Count); ++i)
	{
		UStaticMeshComponent* Comp = NewObject<UStaticMeshComponent>(Owner);
		Comp->SetStaticMesh(WeaponMeshes[i]);
		Comp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Comp->SetCastShadow(false);   // the body already casts the soldier's shadow; saves phone shadow cost
		Comp->SetRelativeScale3D(FVector(GunMeshScale));
		Comp->RegisterComponent();
		// UpdateWeaponTransform drives world placement from hand_r in 3P or attaches directly to FirstPersonCamera in 1P.
		Comp->AttachToComponent(Owner->GetRootComponent(), FAttachmentTransformRules::KeepWorldTransform);
		MeshComponents.Add(Comp);
	}
	ResetAmmo();
	UpdateMeshVisibility();
	UpdateWeaponTransform(0.f);
}

void UCedarWeaponComponent::ResetAmmo()
{
	for (int32 i = 0; i < static_cast<int32>(ECedarWeapon::Count); ++i)
	{
		const FCedarWeaponSpec& Spec = CedarGame::GetWeaponSpec(static_cast<ECedarWeapon>(i));
		States[i].Magazine = Spec.MagazineSize;
		States[i].Reserve = Spec.ReserveAmmo;
	}
	ReloadStartTime = 0.0;
	ReloadEndTime = 0.0;
	Current = ECedarWeapon::Rifle;
	LastGun = ECedarWeapon::Rifle;
	CurrentFpsOffset = FpsHipOffsets[0];
	UpdateMeshVisibility();
}

float UCedarWeaponComponent::GetReloadProgress() const
{
	if (!IsReloading() || ReloadEndTime <= ReloadStartTime)
	{
		return 0.f;
	}
	const double Now = GetWorld() ? GetWorld()->GetTimeSeconds() : ReloadStartTime;
	return FMath::Clamp(static_cast<float>((Now - ReloadStartTime) / (ReloadEndTime - ReloadStartTime)), 0.f, 1.f);
}

void UCedarWeaponComponent::SetTriggerHeld(bool bHeld)
{
	bTriggerHeld = bHeld;
	if (!bHeld)
	{
		bTriggerConsumed = false;
	}
}

void UCedarWeaponComponent::Equip(ECedarWeapon Weapon)
{
	if (Weapon == Current || Weapon == ECedarWeapon::Count)
	{
		return;
	}
	if (Weapon != ECedarWeapon::Knife)
	{
		LastGun = Weapon;
	}
	else
	{
		bAimingDownSights = false;
	}
	Current = Weapon;
	ReloadStartTime = 0.0;
	ReloadEndTime = 0.0;   // switching cancels a reload, like in most shooters
	// Holding fire through a swap needs a fresh press; otherwise the next press fires straight away.
	bTriggerConsumed = bTriggerHeld;
	const int32 Idx = FMath::Clamp(static_cast<int32>(Current), 0, static_cast<int32>(ECedarWeapon::Count) - 1);
	CurrentFpsOffset = bAimingDownSights ? FpsAdsOffsets[Idx] : FpsHipOffsets[Idx];
	UpdateMeshVisibility();
	if (ACedarCharacter* Owner = GetCedarOwner())
	{
		Owner->PlayEquipAnim(Weapon);
	}
}

void UCedarWeaponComponent::CycleGun()
{
	// Rifle -> Pistol -> Sniper -> Rifle; from the knife, go back to the last gun.
	if (Current == ECedarWeapon::Knife)
	{
		Equip(LastGun);
		return;
	}
	const int32 Next = (static_cast<int32>(Current) + 1) % static_cast<int32>(ECedarWeapon::Knife);
	Equip(static_cast<ECedarWeapon>(Next));
}

void UCedarWeaponComponent::QuickKnife()
{
	Equip(Current == ECedarWeapon::Knife ? LastGun : ECedarWeapon::Knife);
}

void UCedarWeaponComponent::StartReload()
{
	const FCedarWeaponSpec& Spec = GetSpec();
	FCedarWeaponState& State = States[static_cast<int32>(Current)];
	if (Spec.MagazineSize == 0 || IsReloading() || State.Magazine >= Spec.MagazineSize || State.Reserve <= 0)
	{
		return;
	}
	bAimingDownSights = false;   // reloading drops out of ADS/scope
	const double Now = GetWorld()->GetTimeSeconds();
	ReloadStartTime = Now;
	ReloadEndTime = Now + Spec.ReloadS;
	if (ACedarCharacter* Owner = GetCedarOwner())
	{
		Owner->PlayReloadAnim(Current, Spec.ReloadS);
		if (Owner->IsPlayerControlled())
		{
			if (UCedarAudioSubsystem* Audio = GetWorld()->GetSubsystem<UCedarAudioSubsystem>())
			{
				Audio->Play2D(ECedarSound::ReloadStart, 0.7f);
			}
		}
	}
}

void UCedarWeaponComponent::FinishReload()
{
	const FCedarWeaponSpec& Spec = GetSpec();
	FCedarWeaponState& State = States[static_cast<int32>(Current)];
	const int32 Needed = Spec.MagazineSize - State.Magazine;
	const int32 Taken = FMath::Min(Needed, State.Reserve);
	State.Magazine += Taken;
	State.Reserve -= Taken;
	ReloadStartTime = 0.0;
	ReloadEndTime = 0.0;
	if (const ACedarCharacter* Owner = GetCedarOwner(); Owner && Owner->IsPlayerControlled())
	{
		if (UCedarAudioSubsystem* Audio = GetWorld()->GetSubsystem<UCedarAudioSubsystem>())
		{
			Audio->Play2D(ECedarSound::ReloadFinish, 0.75f);
		}
	}
}

void UCedarWeaponComponent::UpdateMeshVisibility()
{
	const ACedarCharacter* Owner = GetCedarOwner();
	const bool bHideAll = Owner == nullptr || Owner->IsDead() || (Owner->IsPlayerControlled() && Owner->IsSniperScoped());
	for (int32 i = 0; i < MeshComponents.Num(); ++i)
	{
		if (MeshComponents[i])
		{
			const bool bWantVisible = !bHideAll && i == static_cast<int32>(Current);
			if (MeshComponents[i]->IsVisible() != bWantVisible)
			{
				MeshComponents[i]->SetVisibility(bWantVisible);
			}
		}
	}
}

FVector UCedarWeaponComponent::GetMuzzleWorldLocation() const
{
	const int32 Idx = FMath::Clamp(static_cast<int32>(Current), 0, static_cast<int32>(ECedarWeapon::Count) - 1);
	if (MeshComponents.IsValidIndex(Idx) && MeshComponents[Idx] && MeshComponents[Idx]->IsVisible())
	{
		const FTransform Xform = MeshComponents[Idx]->GetComponentTransform();
		return Xform.TransformPosition(FVector(MuzzleLengthsCm[Idx], 0.f, 0.f));
	}
	if (const ACedarCharacter* Owner = GetCedarOwner())
	{
		return Owner->GetActorLocation() + Owner->GetActorForwardVector() * 45.f + FVector(0.f, 0.f, 35.f);
	}
	return FVector::ZeroVector;
}

void UCedarWeaponComponent::UpdateWeaponAttachment(bool bWantFpsAttach, ACedarCharacter* Owner, int32 ActiveIdx)
{
	if (bWantFpsAttach == bAttachedToFpsCamera || Owner == nullptr)
	{
		return;
	}
	USceneComponent* TargetParent = bWantFpsAttach
		? static_cast<USceneComponent*>(Owner->GetFirstPersonCamera())
		: static_cast<USceneComponent*>(Owner->GetRootComponent());
	if (TargetParent == nullptr)
	{
		return;
	}
	const FAttachmentTransformRules Rules = bWantFpsAttach
		? FAttachmentTransformRules::KeepRelativeTransform
		: FAttachmentTransformRules::KeepWorldTransform;
	for (UStaticMeshComponent* Comp : MeshComponents)
	{
		if (Comp)
		{
			Comp->AttachToComponent(TargetParent, Rules);
		}
	}
	bAttachedToFpsCamera = bWantFpsAttach;
	if (bWantFpsAttach)
	{
		CurrentFpsOffset = bAimingDownSights ? FpsAdsOffsets[ActiveIdx] : FpsHipOffsets[ActiveIdx];
	}
}

void UCedarWeaponComponent::UpdateWeaponTransform(float DeltaTime)
{
	WeaponKickCm = FMath::FInterpTo(WeaponKickCm, 0.f, DeltaTime, KickRecoverySpeed);
	UpdateMeshVisibility();

	const int32 Idx = static_cast<int32>(Current);
	ACedarCharacter* Owner = GetCedarOwner();
	if (Owner == nullptr || !MeshComponents.IsValidIndex(Idx) || MeshComponents[Idx] == nullptr)
	{
		return;
	}

	const bool bWantFps = Owner->IsFirstPerson() && Owner->IsPlayerControlled();
	UpdateWeaponAttachment(bWantFps, Owner, Idx);

	UStaticMeshComponent* ActiveMesh = MeshComponents[Idx];
	if (!ActiveMesh->IsVisible())
	{
		return;
	}

	const double Now = GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0;
	const float SlashElapsed = static_cast<float>(Now - LastFireTime);
	const bool bSlashing = (Current == ECedarWeapon::Knife) && SlashElapsed >= 0.f && SlashElapsed < KnifeSlashDurationS;
	const float SlashT = bSlashing ? (SlashElapsed / KnifeSlashDurationS) : 0.f;
	const float SlashSwing = bSlashing ? FMath::Sin(PI * SlashT) : 0.f;

	if (bWantFps)
	{
		// Attached directly to FirstPersonCamera so local offsets move in lockstep with camera updates (zero jitter).
		const FVector TargetOff = bAimingDownSights ? FpsAdsOffsets[Idx] : FpsHipOffsets[Idx];
		CurrentFpsOffset = (DeltaTime > 0.f) ? FMath::VInterpTo(CurrentFpsOffset, TargetOff, DeltaTime, FpsAdsInterpSpeed) : TargetOff;
		FVector RelPos = CurrentFpsOffset - FVector(WeaponKickCm, 0.f, 0.f);
		FRotator RelRot = bAimingDownSights ? FRotator::ZeroRotator : FpsHipRotations[Idx];
		if (IsReloading())
		{
			RelRot.Pitch += ReloadDipPitchDeg;
		}
		if (bSlashing)
		{
			RelPos += FVector(12.f * SlashSwing, -18.f * (SlashT - 0.5f) * 2.f * SlashSwing, -4.f * SlashSwing);
			RelRot += FRotator(FMath::Lerp(25.f, -25.f, SlashT) * SlashSwing,
				FMath::Lerp(55.f, -55.f, SlashT) * SlashSwing, 40.f * SlashSwing);
		}
		ActiveMesh->SetRelativeLocationAndRotation(RelPos, RelRot);
		return;
	}

	// Third person: anchor grip inside hand_r and align long guns along the actual two-hand vector (hand_r -> hand_l).
	const USkeletalMeshComponent* Skel = Owner->GetMesh();
	const AController* C = Owner->GetController();
	const FRotator RawAim = C ? C->GetControlRotation() : Owner->GetActorRotation();
	FRotator WeaponRot(FMath::Clamp(RawAim.Pitch, -45.f, 45.f), RawAim.Yaw, 0.f);
	const FVector AimFwd = WeaponRot.Vector();
	const FVector AimRight = FRotationMatrix(WeaponRot).GetScaledAxis(EAxis::Y);
	const FVector HandRPos = (Skel && Skel->DoesSocketExist(HandRSocket))
		? Skel->GetSocketLocation(HandRSocket)
		: (Owner->GetActorLocation() + FVector(0.f, 0.f, 20.f) + AimRight * 20.f);

	const bool bLongGun = (Current == ECedarWeapon::Rifle || Current == ECedarWeapon::Sniper);
	if (bLongGun && !Owner->IsPlayingActionAnim() && Skel && Skel->DoesSocketExist(HandLSocket))
	{
		const FVector HandLPos = Skel->GetSocketLocation(HandLSocket);
		const FVector TwoHandRaw = HandLPos - HandRPos;
		const float TwoHandDist = TwoHandRaw.Size();
		if (TwoHandDist >= MinTwoHandDistCm && TwoHandDist <= MaxTwoHandDistCm)
		{
			const FVector BarrelTarget = TwoHandRaw - FVector::UpVector * ForendHeightOffsetsCm[Idx];
			const FVector TwoHandDir = BarrelTarget.GetSafeNormal();
			if (FVector::DotProduct(TwoHandDir, AimFwd) >= MinTwoHandAimDot)
			{
				WeaponRot = FRotationMatrix::MakeFromXZ(TwoHandDir, FVector::UpVector).Rotator();
			}
		}
	}

	if (IsReloading() && !Owner->IsPlayingActionAnim())
	{
		WeaponRot.Pitch += MovingReloadTiltDeg;
	}
	if (bSlashing)
	{
		WeaponRot.Pitch += FMath::Lerp(25.f, -25.f, SlashT) * SlashSwing;
		WeaponRot.Yaw += FMath::Lerp(55.f, -55.f, SlashT) * SlashSwing;
		WeaponRot.Roll += 40.f * SlashSwing;
	}
	const FMatrix RotMat = FRotationMatrix(WeaponRot);
	const FVector WeaponPos = HandRPos
		+ RotMat.TransformVector(GripPivotOffsets[Idx])
		- RotMat.GetScaledAxis(EAxis::X) * WeaponKickCm;
	ActiveMesh->SetWorldLocationAndRotation(WeaponPos, WeaponRot);
}

bool UCedarWeaponComponent::CanFire(double Now) const
{
	const FCedarWeaponSpec& Spec = GetSpec();
	if (!bTriggerHeld || IsReloading() || Now - LastFireTime < Spec.FireIntervalS)
	{
		return false;
	}
	if (!Spec.bAutomatic && bTriggerConsumed)
	{
		return false;
	}
	const ACedarCharacter* Owner = GetCedarOwner();
	const ACedarTDMGameMode* Mode = GetWorld()->GetAuthGameMode<ACedarTDMGameMode>();
	return Owner && !Owner->IsDead() && !(Mode && Mode->IsMatchOver());   // no shooting after the final kill
}

void UCedarWeaponComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	const double Now = GetWorld()->GetTimeSeconds();
	if (IsReloading() && Now >= ReloadEndTime)
	{
		FinishReload();
	}
	if (CanFire(Now))
	{
		FireOnce(Now);
	}
	UpdateWeaponTransform(DeltaTime);
}

void UCedarWeaponComponent::PlayWeaponAudio() const
{
	const ACedarCharacter* Owner = GetCedarOwner();
	UCedarAudioSubsystem* Audio = GetWorld() ? GetWorld()->GetSubsystem<UCedarAudioSubsystem>() : nullptr;
	if (Owner == nullptr || Audio == nullptr)
	{
		return;
	}
	ECedarSound Cue = ECedarSound::RifleShot;
	switch (Current)
	{
	case ECedarWeapon::Rifle:  Cue = ECedarSound::RifleShot; break;
	case ECedarWeapon::Pistol: Cue = ECedarSound::PistolShot; break;
	case ECedarWeapon::Sniper: Cue = ECedarSound::SniperShot; break;
	case ECedarWeapon::Knife:  Cue = ECedarSound::KnifeSwing; break;
	default: break;
	}
	const float Pitch = FMath::FRandRange(0.94f, 1.06f);
	if (Owner->IsPlayerControlled())
	{
		Audio->Play2D(Cue, Current == ECedarWeapon::Sniper ? 0.95f : 0.78f, Pitch);
	}
	else
	{
		Audio->PlayAtLocation(Cue, Owner->GetActorLocation(), 0.75f, Pitch);
	}
}

void UCedarWeaponComponent::FireOnce(double Now)
{
	const FCedarWeaponSpec& Spec = GetSpec();
	FCedarWeaponState& State = States[static_cast<int32>(Current)];
	if (Spec.MagazineSize > 0 && State.Magazine <= 0)
	{
		StartReload();   // auto-reload on an empty trigger pull, which mobile players expect
		return;
	}
	LastFireTime = Now;
	bTriggerConsumed = true;
	++ShotsFired;
	const int32 Idx = FMath::Clamp(static_cast<int32>(Current), 0, static_cast<int32>(ECedarWeapon::Count) - 1);
	WeaponKickCm = FMath::Min(12.f, WeaponKickCm + ShotKickCm[Idx]);
	PlayWeaponAudio();

	if (Current == ECedarWeapon::Knife)
	{
		SwingKnife(Spec);
		return;
	}
	--State.Magazine;
	FireGun(Spec);
	if (ACedarCharacter* Owner = GetCedarOwner())
	{
		const float RecoilScale = Owner->IsProne() ? ProneRecoilScale : 1.f;
		Owner->ApplyRecoil(Spec.RecoilPitchDeg * RecoilScale);
		if (ACedarTDMGameMode* Mode = GetWorld()->GetAuthGameMode<ACedarTDMGameMode>())
		{
			Mode->ReportGunshot(Owner);
		}
	}
	if (State.Magazine <= 0)
	{
		StartReload();
	}
}

void UCedarWeaponComponent::DrawShotVisuals(const FVector& Muzzle, const FVector& EndPoint, bool bHit, bool bHitSoldier) const
{
	UWorld* World = GetWorld();
	ULineBatchComponent* Lines = World ? World->GetLineBatcher(UWorld::ELineBatcherType::World) : nullptr;
	if (Lines == nullptr)
	{
		return;
	}
	const ACedarCharacter* Owner = GetCedarOwner();
	const bool bAlpha = Owner && Owner->GetTeam() == ECedarTeam::Alpha;
	const bool bSniper = Current == ECedarWeapon::Sniper;
	const FLinearColor TracerColor = bAlpha ? FLinearColor(1.f, 0.92f, 0.50f, 1.f) : FLinearColor(1.f, 0.35f, 0.14f, 1.f);
	const float TracerLife = bSniper ? 0.16f : 0.08f;
	const float TracerWidth = bSniper ? 2.6f : 1.6f;

	Lines->DrawLine(Muzzle, EndPoint, TracerColor, SDPG_World, TracerWidth, TracerLife);

	bool bNearPlayer = Owner && Owner->IsPlayerControlled();
	if (!bNearPlayer)
	{
		if (const APlayerController* PC = World->GetFirstPlayerController())
		{
			FVector CamLoc;
			FRotator CamRot;
			PC->GetPlayerViewPoint(CamLoc, CamRot);
			bNearPlayer = FVector::DistSquared(CamLoc, Muzzle) <= MaxShotFxDistSq
				|| FVector::DistSquared(CamLoc, EndPoint) <= MaxShotFxDistSq;
		}
	}
	if (!bNearPlayer)
	{
		return;
	}

	const FVector ShotDir = (EndPoint - Muzzle).GetSafeNormal();
	if (!Owner || !(Owner->IsPlayerControlled() && Owner->IsSniperScoped()))
	{
		const float FlashLen = bSniper ? 24.f : 16.f;
		Lines->DrawLine(Muzzle, Muzzle + ShotDir * FlashLen, FLinearColor(1.f, 0.88f, 0.35f, 1.f), SDPG_World, 3.0f, 0.045f);
	}
	if (bHit)
	{
		const FLinearColor SparkColor = bHitSoldier ? FLinearColor(1.f, 0.15f, 0.12f, 1.f) : FLinearColor(1.f, 0.78f, 0.25f, 1.f);
		Lines->DrawLine(EndPoint - ShotDir * 12.f, EndPoint + FVector(0.f, 0.f, 12.f), SparkColor, SDPG_World, 2.2f, 0.11f);
	}
}

void UCedarWeaponComponent::FireGun(const FCedarWeaponSpec& Spec)
{
	ACedarCharacter* Owner = GetCedarOwner();
	FVector Origin, Dir;
	Owner->GetAimRay(Origin, Dir);
	float SpreadDeg = bAimingDownSights ? Spec.AdsSpreadDeg : Spec.HipSpreadDeg;
	if (Owner->IsProne())
	{
		SpreadDeg *= bAimingDownSights ? ProneAdsSpreadScale : ProneSpreadScale;
	}
	else if (Owner->bIsCrouched && !bAimingDownSights)
	{
		SpreadDeg *= CrouchSpreadScale;
	}
	Dir = FMath::VRandCone(Dir, FMath::DegreesToRadians(SpreadDeg * 0.5f));
	FCollisionQueryParams Params(SCENE_QUERY_STAT(CedarGun), false, Owner);
	Params.bReturnPhysicalMaterial = false;
	FHitResult Hit;
	const FVector End = Origin + Dir * Spec.RangeCm;
	const bool bHit = GetWorld()->LineTraceSingleByChannel(Hit, Origin, End, ECC_Visibility, Params);
	const bool bHitSoldier = bHit && Cast<ACedarCharacter>(Hit.GetActor()) != nullptr;
	if (bHit)
	{
		ApplyDamageToHit(Hit, Spec, Hit.Distance);
	}
	const FVector Muzzle = (Owner->IsPlayerControlled() && Owner->IsSniperScoped()) ? (Origin + Dir * 60.f) : GetMuzzleWorldLocation();
	DrawShotVisuals(Muzzle, bHit ? Hit.ImpactPoint : End, bHit, bHitSoldier);
}

void UCedarWeaponComponent::SwingKnife(const FCedarWeaponSpec& Spec)
{
	ACedarCharacter* Owner = GetCedarOwner();
	Owner->PlayKnifeAnim();
	FVector Origin, Dir;
	Owner->GetAimRay(Origin, Dir);
	// Sweep from the chest, not the camera, so third-person players cannot stab around corners.
	const FVector Start = Owner->GetActorLocation();
	const FVector Flat = FVector(Dir.X, Dir.Y, 0.f).GetSafeNormal();
	FCollisionQueryParams Params(SCENE_QUERY_STAT(CedarKnife), false, Owner);
	FHitResult Hit;
	if (GetWorld()->SweepSingleByChannel(Hit, Start, Start + Flat * Spec.RangeCm, FQuat::Identity, ECC_Visibility,
		FCollisionShape::MakeSphere(KnifeRadiusCm), Params))
	{
		ApplyDamageToHit(Hit, Spec, 0.f);
	}
}

void UCedarWeaponComponent::ApplyDamageToHit(const FHitResult& Hit, const FCedarWeaponSpec& Spec, float DistanceCm)
{
	ACedarCharacter* Victim = Cast<ACedarCharacter>(Hit.GetActor());
	ACedarCharacter* Owner = GetCedarOwner();
	if (Victim == nullptr || Owner == nullptr || Victim->IsDead() || Victim->GetTeam() == Owner->GetTeam())
	{
		return;   // no friendly fire
	}
	const bool bHeadshot = Hit.BoneName == HeadshotBone;
	float Falloff = 1.f;
	if (DistanceCm > Spec.FalloffStartCm && Spec.RangeCm > Spec.FalloffStartCm)
	{
		const float T = (DistanceCm - Spec.FalloffStartCm) / (Spec.RangeCm - Spec.FalloffStartCm);
		Falloff = FMath::Lerp(1.f, Spec.FalloffMinFraction, FMath::Clamp(T, 0.f, 1.f));
	}
	const float Damage = Spec.Damage * Falloff * (bHeadshot ? Spec.HeadshotMultiplier : 1.f);
	Victim->ReceiveHit(Damage, bHeadshot, Owner->GetController(), Owner);
	LastHitTime = GetWorld()->GetTimeSeconds();
	bLastHitHeadshot = bHeadshot;
	++ShotsHit;
	if (Owner->IsPlayerControlled())
	{
		if (UCedarAudioSubsystem* Audio = GetWorld()->GetSubsystem<UCedarAudioSubsystem>())
		{
			Audio->Play2D(bHeadshot ? ECedarSound::HeadshotHit : ECedarSound::HitMarker, 0.85f);
		}
	}
}
