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

/** 8-way horizontal locomotion sectors relative to character facing. */
enum class ECedarMoveDir : uint8
{
	Fwd,
	FwdRight,
	Right,
	BwdRight,
	Bwd,
	BwdLeft,
	Left,
	FwdLeft,
	Count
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
	void SetFirstPerson(bool bEnable);
	bool IsSniperScoped() const;
	bool IsProne() const { return Stance == ECedarStance::Prone; }
	ECedarStance GetStance() const { return Stance; }
	bool SetStance(ECedarStance Desired);
	bool HasTwoHandedStance() const;
	const TArray<FCedarDamageMarker>& GetRecentDamage() const { return RecentDamage; }
	double GetLastDamagedTime() const { return LastDamagedTime; }
	/** Lets go of every held key, stick and trigger (before input is disabled, release events never arrive). */
	void ClearHeldInput();

	// Upper-body / slot weapon montages on ABP_Unarmed's DefaultSlot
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
	virtual void TouchProne() override;
	virtual void TouchJump() override;
	virtual void TouchReload() override;
	virtual void TouchSwapWeapon() override;
	virtual void TouchKnife() override;
	virtual void TouchToggleView() override;
	virtual bool IsTouchAiming() const override;
	virtual bool IsTouchCrouching() const override { return bIsCrouched; }
	virtual bool IsTouchProning() const override { return Stance == ECedarStance::Prone; }

	/** Touch look sensitivity (degrees per 100 px) and aim-assist strength 0..1, set from settings. */
	float LookSensitivity = 9.f;
	float AimAssistStrength = 1.f;

protected:
	virtual void Tick(float DeltaSeconds) override;
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;
	virtual void OnStartCrouch(float HalfHeightAdjust, float ScaledHalfHeightAdjust) override;
	virtual void OnEndCrouch(float HalfHeightAdjust, float ScaledHalfHeightAdjust) override;

private:
	void HandleDeath(AController* Killer, bool bHeadshot);
	void UpdateCamera(float DeltaSeconds);
	void UpdateMovementSpeed();
	void UpdateProneGroundAlign(float DeltaSeconds);
	void UpdateWeaponHold(float DeltaSeconds);
	void SetHeadHidden(bool bHidden);
	void UpdateFirstPersonEye(float DeltaSeconds);
	FVector GetAnimatedHeadLocation() const;
	float ProbeGroundZ(const FVector& At) const;
	void ApplyMoveInput();
	float ComputeAimAssistScale() const;
	bool CanFitCapsuleHalfHeight(float TargetHalfHeight) const;
	bool ApplyCapsuleHalfHeight(float TargetHalfHeight);
	bool EnterProne();
	bool ExitProne(ECedarStance TargetStance);
	void InitTeamMaterials();
	void ApplyTeamTint(const FLinearColor& Tint);
	void UpdateHitFlash(float DeltaSeconds);
	void UpdateWeaponStance();
	void PlayActionMontage(UAnimSequence* Seq, float PlayRate = 1.f, float BlendTime = 0.12f, bool bIsKnife = false);
	ECedarMoveDir ComputeMoveDir(const FVector& Velocity);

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
	TObjectPtr<UAnimSequence> RifleJumpFallAnim;
	UPROPERTY()
	TArray<TObjectPtr<UAnimSequence>> RifleJogAnims;
	UPROPERTY()
	TArray<TObjectPtr<UAnimSequence>> RifleWalkAnims;

	UPROPERTY()
	TObjectPtr<UAnimSequence> PistolIdleAdsAnim;
	UPROPERTY()
	TObjectPtr<UAnimSequence> PistolReloadAnim;
	UPROPERTY()
	TObjectPtr<UAnimSequence> PistolEquipAnim;
	UPROPERTY()
	TObjectPtr<UAnimSequence> PistolJumpFallAnim;
	UPROPERTY()
	TArray<TObjectPtr<UAnimSequence>> PistolJogAnims;
	UPROPERTY()
	TArray<TObjectPtr<UAnimSequence>> PistolWalkAnims;

	UPROPERTY()
	TObjectPtr<UAnimSequence> KnifeAttackAnim;

	// Optional drop-in crouch & prone animations (loaded when imported at the paths defined in CedarCharacter.cpp).
	UPROPERTY()
	TObjectPtr<UAnimSequence> RifleCrouchIdleAnim;
	UPROPERTY()
	TArray<TObjectPtr<UAnimSequence>> RifleCrouchWalkAnims;
	UPROPERTY()
	TObjectPtr<UAnimSequence> PistolCrouchIdleAnim;
	UPROPERTY()
	TArray<TObjectPtr<UAnimSequence>> PistolCrouchWalkAnims;
	UPROPERTY()
	TObjectPtr<UAnimSequence> RifleProneIdleAnim;
	UPROPERTY()
	TArray<TObjectPtr<UAnimSequence>> RifleProneCrawlAnims;
	UPROPERTY()
	TObjectPtr<UAnimSequence> PistolProneIdleAnim;
	UPROPERTY()
	TArray<TObjectPtr<UAnimSequence>> PistolProneCrawlAnims;
	UPROPERTY()
	TObjectPtr<UAnimSequence> RifleProneReloadAnim;
	UPROPERTY()
	TObjectPtr<UAnimSequence> PistolProneReloadAnim;

	UPROPERTY()
	TMap<TObjectPtr<UAnimSequence>, TObjectPtr<UAnimMontage>> CachedLoopMontages;
	UPROPERTY()
	TMap<TObjectPtr<UAnimSequence>, TObjectPtr<UAnimMontage>> CachedOneShotMontages;

	TWeakObjectPtr<UAnimMontage> ActiveActionMontage;
	TWeakObjectPtr<UAnimMontage> ActiveLocoMontage;
	TArray<FCedarDamageMarker> RecentDamage;
	double LastDamagedTime = -100.0;
	float HitFlashRemaining = 0.f;
	bool bActionIsKnife = false;
	ECedarMoveDir LastMoveDir = ECedarMoveDir::Fwd;

	ECedarTeam Team = ECedarTeam::None;
	ECedarStance Stance = ECedarStance::Standing;
	float DefaultCapsuleHalfHeight = 88.f;
	float DefaultMeshRelativeZ = -90.f;
	FVector2D TouchAxis = FVector2D::ZeroVector;
	float HoldAlpha = 0.f;           // blend of the two-hand arm hold over the clip's own arms
	bool bHeadHidden = false;
	bool bFirstPersonEyeValid = false;
	FVector FirstPersonEye = FVector::ZeroVector;
	float ProneGroundPitch = 0.f;   // current slope tilt of the lying body (degrees, nose up positive)
	float ProneTurnInput = 0.f;   // -1..1 stick sideways while prone (turns in place, picks the turn clip)
	float KeyForwardValue = 0.f;
	float KeyBackValue = 0.f;
	float KeyLeftValue = 0.f;
	float KeyRightValue = 0.f;
	bool bFirstPerson = false;
};
