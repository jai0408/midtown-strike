#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "CedarTouchInput.h"
#include "CedarTypes.h"
#include "CedarCharacter.generated.h"

class UCameraComponent;
class UCedarHealthComponent;
class UCedarWeaponComponent;
class USpringArmComponent;
class UStaticMesh;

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

	/** Where shots start and which way they go: the camera for the player, the eyes for bots. */
	void GetAimRay(FVector& OutOrigin, FVector& OutDir) const;
	void ApplyRecoil(float PitchDeg);
	void ReceiveHit(float Damage, bool bHeadshot, AController* InstigatorController, ACedarCharacter* Attacker);
	bool IsFirstPerson() const { return bFirstPerson; }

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

	// Keyboard + mouse (Mac testing)
	void KeyW(float Value) { KeyForwardValue = Value; }
	void KeyS(float Value) { KeyBackValue = Value; }
	void KeyA(float Value) { KeyLeftValue = Value; }
	void KeyD(float Value) { KeyRightValue = Value; }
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

	ECedarTeam Team = ECedarTeam::None;
	FVector2D TouchAxis = FVector2D::ZeroVector;
	float KeyForwardValue = 0.f;
	float KeyBackValue = 0.f;
	float KeyLeftValue = 0.f;
	float KeyRightValue = 0.f;
	bool bFirstPerson = false;
};
