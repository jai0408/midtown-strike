#include "CedarWeaponComponent.h"

#include "CedarCharacter.h"
#include "CedarTDMGameMode.h"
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
	// hand_r points its X axis along the fingers; this turns the barrel (+X in Scripts/decimate_weapons.py) forward.
	const FRotator HandToWeapon(0.f, 90.f, 0.f);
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
		Comp->SetRelativeRotation(HandToWeapon);
		Comp->RegisterComponent();
		Comp->AttachToComponent(Owner->GetMesh(), FAttachmentTransformRules::SnapToTargetNotIncludingScale, HandSocket);
		Comp->SetRelativeRotation(HandToWeapon);   // snapping resets the relative transform
		MeshComponents.Add(Comp);
	}
	ResetAmmo();
	UpdateMeshVisibility();
}

void UCedarWeaponComponent::ResetAmmo()
{
	for (int32 i = 0; i < static_cast<int32>(ECedarWeapon::Count); ++i)
	{
		const FCedarWeaponSpec& Spec = CedarGame::GetWeaponSpec(static_cast<ECedarWeapon>(i));
		States[i].Magazine = Spec.MagazineSize;
		States[i].Reserve = Spec.ReserveAmmo;
	}
	ReloadEndTime = 0.0;
	Current = ECedarWeapon::Rifle;
	LastGun = ECedarWeapon::Rifle;
	UpdateMeshVisibility();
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
	Current = Weapon;
	ReloadEndTime = 0.0;   // switching cancels a reload, like in most shooters
	// Holding fire through a swap needs a fresh press; otherwise the next press fires straight away.
	bTriggerConsumed = bTriggerHeld;
	UpdateMeshVisibility();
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
	ReloadEndTime = GetWorld()->GetTimeSeconds() + Spec.ReloadS;
}

void UCedarWeaponComponent::FinishReload()
{
	const FCedarWeaponSpec& Spec = GetSpec();
	FCedarWeaponState& State = States[static_cast<int32>(Current)];
	const int32 Needed = Spec.MagazineSize - State.Magazine;
	const int32 Taken = FMath::Min(Needed, State.Reserve);
	State.Magazine += Taken;
	State.Reserve -= Taken;
	ReloadEndTime = 0.0;
}

void UCedarWeaponComponent::UpdateMeshVisibility()
{
	for (int32 i = 0; i < MeshComponents.Num(); ++i)
	{
		if (MeshComponents[i])
		{
			MeshComponents[i]->SetVisibility(i == static_cast<int32>(Current));
		}
	}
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

void UCedarWeaponComponent::FireGun(const FCedarWeaponSpec& Spec)
{
	ACedarCharacter* Owner = GetCedarOwner();
	FVector Origin, Dir;
	Owner->GetAimRay(Origin, Dir);
	const float SpreadDeg = bAimingDownSights ? Spec.AdsSpreadDeg : Spec.HipSpreadDeg;
	Dir = FMath::VRandCone(Dir, FMath::DegreesToRadians(SpreadDeg * 0.5f));
	FCollisionQueryParams Params(SCENE_QUERY_STAT(CedarGun), false, Owner);
	Params.bReturnPhysicalMaterial = false;
	FHitResult Hit;
	const FVector End = Origin + Dir * Spec.RangeCm;
	if (GetWorld()->LineTraceSingleByChannel(Hit, Origin, End, ECC_Visibility, Params))
	{
		ApplyDamageToHit(Hit, Spec, Hit.Distance);
	}
}

void UCedarWeaponComponent::SwingKnife(const FCedarWeaponSpec& Spec)
{
	ACedarCharacter* Owner = GetCedarOwner();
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
	++ShotsHit;
}
