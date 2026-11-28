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

namespace
{
	const FName HandSocket(TEXT("hand_r"));
	const FName HeadshotBone(TEXT("head"));
	constexpr float KnifeRadiusCm = 30.f;
	constexpr float GunMeshScale = 1.f;     // the glTF importer already converts metres to centimetres
	constexpr float CrouchSpreadScale = 0.75f;
	constexpr float KickRecoverySpeed = 35.f;
	constexpr float ReloadDipPitchDeg = -22.f;

	// Muzzle distances along weapon +X (matches SourceAssets/weapons/weapons_manifest.json).
	constexpr float MuzzleLengthsCm[] = { 57.6f, 15.6f, 74.4f, 24.6f };
	constexpr float ShotKickCm[] = { 3.8f, 4.8f, 9.0f, 0.f };

	// First-person viewmodel offsets relative to FirstPersonCamera (X forward, Y right, Z up).
	const FVector FpsHipOffsets[] = {
		FVector(38.f, 17.f, -15.f),   // Rifle
		FVector(36.f, 15.f, -14.f),   // Pistol
		FVector(42.f, 18.f, -16.f),   // Sniper
		FVector(34.f, 15.f, -14.f)    // Knife
	};
	const FVector FpsAdsOffsets[] = {
		FVector(32.f, 3.f, -11.f),
		FVector(32.f, 2.f, -10.f),
		FVector(32.f, 2.f, -11.f),
		FVector(34.f, 15.f, -14.f)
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
	for (int32 i = 0; i < WeaponMeshes.Num() && i < static_cast<int32>(ECedarWeapon::Count); ++i)
	{
		UStaticMeshComponent* Comp = NewObject<UStaticMeshComponent>(Owner);
		Comp->SetStaticMesh(WeaponMeshes[i]);
		Comp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Comp->SetCastShadow(false);   // the body already casts the soldier's shadow; saves phone shadow cost
		Comp->SetRelativeScale3D(FVector(GunMeshScale));
		Comp->RegisterComponent();
		// UpdateWeaponTransform drives world placement directly from hand_r / camera with forward aim rotation.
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
			MeshComponents[i]->SetVisibility(!bHideAll && i == static_cast<int32>(Current));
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

void UCedarWeaponComponent::UpdateWeaponTransform(float DeltaTime)
{
	WeaponKickCm = FMath::FInterpTo(WeaponKickCm, 0.f, DeltaTime, KickRecoverySpeed);
	UpdateMeshVisibility();

	const int32 Idx = static_cast<int32>(Current);
	if (!MeshComponents.IsValidIndex(Idx) || MeshComponents[Idx] == nullptr || !MeshComponents[Idx]->IsVisible())
	{
		return;
	}
	ACedarCharacter* Owner = GetCedarOwner();
	if (Owner == nullptr)
	{
		return;
	}

	UStaticMeshComponent* ActiveMesh = MeshComponents[Idx];
	if (Owner->IsFirstPerson() && Owner->IsPlayerControlled())
	{
		if (const UCameraComponent* Cam = Owner->GetFirstPersonCamera())
		{
			const FVector CamLoc = Cam->GetComponentLocation();
			const FRotator CamRot = Cam->GetComponentRotation();
			const FVector Offset = bAimingDownSights ? FpsAdsOffsets[Idx] : FpsHipOffsets[Idx];
			const FVector Fwd = CamRot.Vector();
			const FVector Right = FRotationMatrix(CamRot).GetScaledAxis(EAxis::Y);
			const FVector Up = FRotationMatrix(CamRot).GetScaledAxis(EAxis::Z);
			const FVector Pos = CamLoc + Fwd * (Offset.X - WeaponKickCm) + Right * Offset.Y + Up * Offset.Z;
			FRotator Rot = CamRot;
			if (IsReloading())
			{
				Rot.Pitch += ReloadDipPitchDeg;
			}
			ActiveMesh->SetWorldLocationAndRotation(Pos, Rot);
			return;
		}
	}

	// Third person: place at hand_r socket, but orient barrel (+X) forward along the soldier's aim.
	const USkeletalMeshComponent* Skel = Owner->GetMesh();
	const AController* C = Owner->GetController();
	const FRotator RawAim = C ? C->GetControlRotation() : Owner->GetActorRotation();
	const FRotator AimRot(FMath::Clamp(RawAim.Pitch, -45.f, 45.f), RawAim.Yaw, 0.f);
	const FVector Fwd = AimRot.Vector();
	const FVector Right = FRotationMatrix(AimRot).GetScaledAxis(EAxis::Y);
	const FVector HandPos = (Skel && Skel->DoesSocketExist(HandSocket))
		? Skel->GetSocketLocation(HandSocket)
		: (Owner->GetActorLocation() + FVector(0.f, 0.f, 20.f) + Right * 20.f);
	// Slight outward nudge keeps long rifles from clipping the torso while sprinting unarmed.
	const FVector Pos = HandPos + Right * 5.f - Fwd * WeaponKickCm;
	ActiveMesh->SetWorldLocationAndRotation(Pos, AimRot);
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
		Owner->ApplyRecoil(Spec.RecoilPitchDeg);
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
	const float TracerLife = bSniper ? 0.18f : 0.08f;
	const float TracerWidth = bSniper ? 2.6f : 1.6f;

	// Tracer starts at the visible muzzle when it sits in front of the shot path, otherwise slightly ahead of the camera.
	const FVector ShotDir = (EndPoint - Muzzle).GetSafeNormal();
	Lines->DrawLine(Muzzle, EndPoint, TracerColor, SDPG_World, TracerWidth, TracerLife);

	// Compact 3-axis muzzle flash cross at the barrel tip.
	if (!Owner || !(Owner->IsPlayerControlled() && Owner->IsSniperScoped()))
	{
		const FLinearColor FlashColor(1.f, 0.88f, 0.35f, 1.f);
		const float FlashR = bSniper ? 16.f : 11.f;
		Lines->DrawLine(Muzzle - FVector(FlashR, 0.f, 0.f), Muzzle + FVector(FlashR, 0.f, 0.f), FlashColor, SDPG_World, 2.8f, 0.045f);
		Lines->DrawLine(Muzzle - FVector(0.f, FlashR, 0.f), Muzzle + FVector(0.f, FlashR, 0.f), FlashColor, SDPG_World, 2.8f, 0.045f);
		Lines->DrawLine(Muzzle - FVector(0.f, 0.f, FlashR), Muzzle + FVector(0.f, 0.f, FlashR), FlashColor, SDPG_World, 2.8f, 0.045f);
	}

	if (bHit)
	{
		const FLinearColor SparkColor = bHitSoldier ? FLinearColor(1.f, 0.15f, 0.12f, 1.f) : FLinearColor(1.f, 0.78f, 0.25f, 1.f);
		const float SparkR = 12.f;
		const FVector Back = EndPoint - ShotDir * SparkR;
		Lines->DrawLine(Back, EndPoint + FVector(0.f, 0.f, SparkR), SparkColor, SDPG_World, 2.2f, 0.12f);
		Lines->DrawLine(Back, EndPoint + FVector(SparkR * 0.7f, -SparkR * 0.7f, 0.f), SparkColor, SDPG_World, 2.2f, 0.12f);
		Lines->DrawLine(Back, EndPoint + FVector(-SparkR * 0.7f, SparkR * 0.7f, 0.f), SparkColor, SDPG_World, 2.2f, 0.12f);
	}
}

void UCedarWeaponComponent::FireGun(const FCedarWeaponSpec& Spec)
{
	ACedarCharacter* Owner = GetCedarOwner();
	FVector Origin, Dir;
	Owner->GetAimRay(Origin, Dir);
	float SpreadDeg = bAimingDownSights ? Spec.AdsSpreadDeg : Spec.HipSpreadDeg;
	if (Owner->bIsCrouched && !bAimingDownSights)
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
