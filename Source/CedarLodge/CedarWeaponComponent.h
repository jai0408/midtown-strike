#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "CedarTypes.h"
#include "CedarWeaponComponent.generated.h"

class ACedarCharacter;
class UStaticMesh;
class UStaticMeshComponent;

struct FCedarWeaponState
{
	int32 Magazine = 0;
	int32 Reserve = 0;
};

/** Carries all four weapons: hitscan rifle, pistol and sniper, plus a knife. Fire timing, ammo, reload, spread. */
UCLASS(ClassGroup = (Cedar))
class CEDARLODGE_API UCedarWeaponComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UCedarWeaponComponent();

	void InitLoadout(const TArray<UStaticMesh*>& WeaponMeshes);
	void ResetAmmo();

	void SetTriggerHeld(bool bHeld);
	void SetAiming(bool bAiming) { bAimingDownSights = bAiming; }
	void Equip(ECedarWeapon Weapon);
	void CycleGun();
	void QuickKnife();
	void StartReload();

	ECedarWeapon GetCurrent() const { return Current; }
	const FCedarWeaponSpec& GetSpec() const { return CedarGame::GetWeaponSpec(Current); }
	const FCedarWeaponState& GetState() const { return States[static_cast<int32>(Current)]; }
	const FCedarWeaponState& GetStateOf(ECedarWeapon Weapon) const { return States[FMath::Clamp(static_cast<int32>(Weapon), 0, static_cast<int32>(ECedarWeapon::Count) - 1)]; }
	/** True after a semi-automatic shot until the trigger is released. */
	bool IsTriggerConsumed() const { return bTriggerConsumed; }
	bool IsReloading() const { return ReloadEndTime > 0.0; }
	float GetReloadProgress() const;
	bool IsAiming() const { return bAimingDownSights; }
	/** Seconds since the last shot or swing; used by the HUD hit marker and by bots for burst pacing. */
	double GetLastFireTime() const { return LastFireTime; }
	double GetLastHitTime() const { return LastHitTime; }
	bool WasLastHitHeadshot() const { return bLastHitHeadshot; }
	int32 GetShotsFired() const { return ShotsFired; }
	int32 GetShotsHit() const { return ShotsHit; }
	FVector GetMuzzleWorldLocation() const;
	/** Aim the weapon and the arm hold follow (control rotation, pitch clamped). */
	FRotator GetHoldAim() const;
	/** Grip-to-support-hand distance along the barrel for the current weapon (0 = one-handed / knife). */
	float GetForegripCm() const;
	/** First person: where the right hand must be so the gun sits on the sight line (ADS) or lower right (hip). */
	bool GetFirstPersonRightHand(const FVector& Eye, bool bAds, FVector& OutHandR) const;

protected:
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

private:
	ACedarCharacter* GetCedarOwner() const;
	bool CanFire(double Now) const;
	void FireOnce(double Now);
	void FireGun(const FCedarWeaponSpec& Spec);
	void SwingKnife(const FCedarWeaponSpec& Spec);
	void ApplyDamageToHit(const FHitResult& Hit, const FCedarWeaponSpec& Spec, float DistanceCm);
	void FinishReload();
	void UpdateMeshVisibility();
	void UpdateWeaponTransform(float DeltaTime);
	void DrawShotVisuals(const FVector& Muzzle, const FVector& EndPoint, bool bHit, bool bHitSoldier) const;
	void PlayWeaponAudio() const;

	FCedarWeaponState States[static_cast<int32>(ECedarWeapon::Count)];
	UPROPERTY()
	TArray<TObjectPtr<UStaticMeshComponent>> MeshComponents;

	ECedarWeapon Current = ECedarWeapon::Rifle;
	ECedarWeapon LastGun = ECedarWeapon::Rifle;
	bool bTriggerHeld = false;
	bool bTriggerConsumed = false;   // semi-automatic weapons fire once per press
	bool bAimingDownSights = false;
	bool bLastHitHeadshot = false;
	float WeaponKickCm = 0.f;
	double LastFireTime = -100.0;
	double LastHitTime = -100.0;
	double ReloadStartTime = 0.0;
	double ReloadEndTime = 0.0;
	int32 ShotsFired = 0;
	int32 ShotsHit = 0;
};
