#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "CedarTouchInput.h"
#include "CedarTypes.h"
#include "CedarCharacter.generated.h"

class UAnimMontage;
class UAnimSequence;
class UCameraComponent;
class UCedarHealthComponent;
class UCedarWeaponComponent;
class UMaterialInstanceDynamic;
class USpringArmComponent;
class UStaticMesh;

/** Recent incoming hit recorded on the player so the HUD can draw a directional damage arrow. */
struct FCedarDamageMarker
{
	FVector SourceLocation = FVector::ZeroVector;
	double Time = 0.0;
	float Damage = 0.f;
};

/** Assets the game mode hands every soldier (they come from ACedarMapInfo so they get cooked with the map). */
struct FCedarSoldierLook
{
	USkeletalMesh* Mesh = nullptr;
	UClass* AnimClass = nullptr;
	TArray<UStaticMesh*> WeaponMeshes;
};

/** A Team Deathmatch soldier, used by both the player and the bots. */
UCLASS()
class CEDARLODGE_API ACedarCharacter : public ACharacter, public ICedarTouchInput
{
	GENERATED_BODY()

public:
	ACedarCharacter();

	void InitSoldier(ECedarTeam InTeam, const FCedarSoldierLook& Look);
	ECedarTeam GetTeam() const { return Team; }
	bool IsDead() const;
	UCedarHealthComponent* GetHealth() const { return Health; }
	UCedarWeaponComponent* GetWeapons() const { return Weapons; }
	UCameraComponent* GetFirstPersonCamera() const { return FirstPersonCamera.Get(); }

	/** Where shots start and which way they go: the camera for the player, the eyes for bots. */
	void GetAimRay(FVector& OutOrigin, FVector& OutDir) const;
	void ApplyRecoil(float PitchDeg);
	void ReceiveHit(float Damage, bool bHeadshot, AController* InstigatorController, ACedarCharacter* Attacker);
	bool IsFirstPerson() const { return bFirstPerson; }
	bool IsSniperScoped() const;
	const TArray<FCedarDamageMarker>& GetRecentDamage() const { return RecentDamage; }
	double GetLastDamagedTime() const { return LastDamagedTime; }
	/** Lets go of every held key, stick and trigger (before input is disabled, release events never arrive). */
	void ClearHeldInput();

	// Upper-body weapon & combat montages on ABP_Unarmed's DefaultSlot
	void PlayReloadAnim(ECedarWeapon Weapon, float DurationS);
	void PlayEquipAnim(ECedarWeapon Weapon);
	void PlayKnifeAnim();
	void StopActionAnim();
	bool IsPlayingActionAnim() const;

	// ICedarTouchInput
	virtual void TouchMove(const FVector2D& Axis) override;
	virtual void TouchLook(const FVector2D& DeltaPixels) override;
	virtual void TouchFire(bool bPressed) override;
	virtual void TouchAim(bool bPressed) override;
	virtual void TouchCrouch() override;
	virtual void TouchJump() override;
	virtual void TouchReload() override;
	virtual void TouchSwapWeapon() override;
	virtual void TouchKnife() override;
	virtual void TouchToggleView() override;
	virtual bool IsTouchAiming() const override;
	virtual bool IsTouchCrouching() const override { return bIsCrouched; }

	/** Touch look sensitivity (degrees per 100 px) and aim-assist strength 0..1, set from settings. */
	float LookSensitivity = 9.f;
	float AimAssistStrength = 1.f;

protected:
	virtual void Tick(float DeltaSeconds) override;
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;

private:
	void HandleDeath(AController* Killer, bool bHeadshot);
	void UpdateCamera(float DeltaSeconds);
	void ApplyMoveInput();
	float ComputeAimAssistScale() const;
	void SetFirstPerson(bool bEnable);
	void InitTeamMaterials();
	void ApplyTeamTint(const FLinearColor& Tint);
	void UpdateHitFlash(float DeltaSeconds);
	void UpdateWeaponStance();
	void PlayActionMontage(UAnimSequence* Seq, float PlayRate = 1.f, float BlendTime = 0.12f);

	// Keyboard + mouse (Mac testing)
	void MouseYaw(float Value);
	void MousePitch(float Value);
	void FirePressed() { TouchFire(true); }
	void FireReleased() { TouchFire(false); }
	void AimPressed() { TouchAim(true); }
	void AimReleased() { TouchAim(false); }

	UPROPERTY(VisibleAnywhere)
	TObjectPtr<USpringArmComponent> CameraBoom;
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UCameraComponent> ThirdPersonCamera;
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UCameraComponent> FirstPersonCamera;
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UCedarHealthComponent> Health;
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UCedarWeaponComponent> Weapons;

	UPROPERTY()
	TArray<TObjectPtr<UMaterialInstanceDynamic>> BodyMaterials;
	UPROPERTY()
	TObjectPtr<UAnimSequence> RifleIdleAdsAnim;
	UPROPERTY()
	TObjectPtr<UAnimSequence> RifleReloadAnim;
	UPROPERTY()
	TObjectPtr<UAnimSequence> RifleEquipAnim;
	UPROPERTY()
	TObjectPtr<UAnimSequence> PistolIdleAdsAnim;
	UPROPERTY()
	TObjectPtr<UAnimSequence> PistolReloadAnim;
	UPROPERTY()
	TObjectPtr<UAnimSequence> PistolEquipAnim;
	UPROPERTY()
	TObjectPtr<UAnimSequence> KnifeAttackAnim;

	TWeakObjectPtr<UAnimMontage> ActiveActionMontage;
	TWeakObjectPtr<UAnimMontage> ActiveIdleMontage;
	TArray<FCedarDamageMarker> RecentDamage;
	double LastDamagedTime = -100.0;
	float HitFlashRemaining = 0.f;
	ECedarWeapon IdleStanceWeapon = ECedarWeapon::Count;

	ECedarTeam Team = ECedarTeam::None;
	FVector2D TouchAxis = FVector2D::ZeroVector;
	float KeyForwardValue = 0.f;
	float KeyBackValue = 0.f;
	float KeyLeftValue = 0.f;
	float KeyRightValue = 0.f;
	bool bFirstPerson = false;
};
