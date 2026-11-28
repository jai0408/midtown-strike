#include "CedarCharacter.h"

#include "Camera/CameraComponent.h"
#include "CedarHealthComponent.h"
#include "CedarTDMGameMode.h"
#include "CedarWeaponComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/InputComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "EngineUtils.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/SpringArmComponent.h"
#include "InputCoreTypes.h"

namespace
{
	constexpr float HipArmLength = 280.f;
	constexpr float AdsArmLength = 120.f;
	constexpr float HipFov = 90.f;
	constexpr float CameraBlendSpeed = 12.f;
	const FVector ShoulderOffset(0.f, 55.f, 65.f);       // over the right shoulder
	const FName HeadSocket(TEXT("head"));
	const FName HeadBone(TEXT("head"));
	constexpr float PixelsPerSensitivityUnit = 100.f;
	constexpr float AimAssistConeDeg = 4.f;              // slow the crosshair within this angle of an enemy
	constexpr float AimAssistMinScale = 0.55f;
	constexpr float AimAssistRangeCm = 4500.f;
	constexpr float MouseDegPerUnit = 1.f;
	constexpr float RecoilToPitchInput = 0.5f;           // AddPitchInput scales by the controller's pitch scale
	constexpr float WalkSpeed = 520.f;
	constexpr float CrouchSpeed = 260.f;
}

ACedarCharacter::ACedarCharacter()
{
	PrimaryActorTick.bCanEverTick = true;
	bUseControllerRotationYaw = true;        // shooters strafe: the body faces where the soldier aims
	GetCharacterMovement()->bOrientRotationToMovement = false;
	GetCharacterMovement()->MaxWalkSpeed = WalkSpeed;
	GetCharacterMovement()->MaxWalkSpeedCrouched = CrouchSpeed;
	GetCharacterMovement()->NavAgentProps.bCanCrouch = true;
	GetCharacterMovement()->bUseRVOAvoidance = true;   // ten soldiers must not shove each other through doors

	// Bullets trace the Visibility channel: the capsule ignores it and the mesh's physics bodies block it,
	// so hits report the exact bone (head for headshots).
	GetCapsuleComponent()->SetCollisionResponseToChannel(ECC_Visibility, ECR_Ignore);
	GetMesh()->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
	GetMesh()->SetCollisionResponseToChannel(ECC_Visibility, ECR_Block);
	GetMesh()->SetRelativeLocationAndRotation(FVector(0.f, 0.f, -90.f), FRotator(0.f, -90.f, 0.f));
	GetMesh()->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
	GetMesh()->bEnableUpdateRateOptimizations = true;   // distant soldiers animate at a lower rate on the phone

	CameraBoom = CreateDefaultSubobject<USpringArmComponent>(TEXT("CameraBoom"));
	CameraBoom->SetupAttachment(RootComponent);
	CameraBoom->TargetArmLength = HipArmLength;
	CameraBoom->SocketOffset = ShoulderOffset;
	CameraBoom->bUsePawnControlRotation = true;
	ThirdPersonCamera = CreateDefaultSubobject<UCameraComponent>(TEXT("ThirdPersonCamera"));
	ThirdPersonCamera->SetupAttachment(CameraBoom, USpringArmComponent::SocketName);
	FirstPersonCamera = CreateDefaultSubobject<UCameraComponent>(TEXT("FirstPersonCamera"));
	FirstPersonCamera->SetupAttachment(GetMesh(), HeadSocket);
	FirstPersonCamera->bUsePawnControlRotation = true;
	FirstPersonCamera->SetAutoActivate(false);

	Health = CreateDefaultSubobject<UCedarHealthComponent>(TEXT("Health"));
	Weapons = CreateDefaultSubobject<UCedarWeaponComponent>(TEXT("Weapons"));
}

void ACedarCharacter::InitSoldier(ECedarTeam InTeam, const FCedarSoldierLook& Look)
{
	Team = InTeam;
	if (Look.Mesh)
	{
		GetMesh()->SetSkeletalMesh(Look.Mesh);
	}
	if (Look.AnimClass)
	{
		GetMesh()->SetAnimInstanceClass(Look.AnimClass);
	}
	Weapons->InitLoadout(Look.WeaponMeshes);
	Health->OnDeath.AddUObject(this, &ACedarCharacter::HandleDeath);
}

bool ACedarCharacter::IsDead() const
{
	return Health == nullptr || Health->IsDead();
}

void ACedarCharacter::GetAimRay(FVector& OutOrigin, FVector& OutDir) const
{
	const AController* C = GetController();
	const FRotator AimRot = C ? C->GetControlRotation() : GetActorRotation();
	OutDir = AimRot.Vector();
	if (C && C->IsPlayerController())
	{
		const UCameraComponent* Cam = bFirstPerson ? FirstPersonCamera.Get() : ThirdPersonCamera.Get();
		// Third person: start level with the character along the aim, so the camera never shoots the wall behind the
		// player and the shot never starts past a wall in front of them. First person starts at the eyes.
		const float SkipCm = bFirstPerson ? 0.f
			: FMath::Max(0.f, FVector::DotProduct(GetActorLocation() - Cam->GetComponentLocation(), OutDir));
		OutOrigin = Cam->GetComponentLocation() + OutDir * SkipCm;
		return;
	}
	OutOrigin = GetPawnViewLocation();
}

void ACedarCharacter::ApplyRecoil(float PitchDeg)
{
	if (IsPlayerControlled())
	{
		AddControllerPitchInput(-PitchDeg * RecoilToPitchInput);
	}
}

void ACedarCharacter::ReceiveHit(float Damage, bool bHeadshot, AController* InstigatorController, ACedarCharacter* Attacker)
{
	Health->ApplyHit(Damage, bHeadshot, InstigatorController);
	if (ACedarTDMGameMode* Mode = GetWorld()->GetAuthGameMode<ACedarTDMGameMode>())
	{
		Mode->ReportDamage(this, Attacker);
	}
}

void ACedarCharacter::HandleDeath(AController* Killer, bool bHeadshot)
{
	Weapons->SetTriggerHeld(false);
	GetCharacterMovement()->DisableMovement();
	GetCapsuleComponent()->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	GetMesh()->SetCollisionProfileName(TEXT("Ragdoll"));
	GetMesh()->SetSimulatePhysics(true);
	if (ACedarTDMGameMode* Mode = GetWorld()->GetAuthGameMode<ACedarTDMGameMode>())
	{
		Mode->ReportKill(this, Killer, bHeadshot);
	}
}

void ACedarCharacter::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (IsDead())
	{
		return;
	}
	ApplyMoveInput();
	if (IsPlayerControlled())
	{
		UpdateCamera(DeltaSeconds);
	}
}

void ACedarCharacter::ApplyMoveInput()
{
	const FVector2D KeyAxis(KeyRightValue - KeyLeftValue, KeyForwardValue - KeyBackValue);
	const FVector2D Axis = TouchAxis.IsNearlyZero() ? KeyAxis : TouchAxis;
	if (Axis.IsNearlyZero() || Controller == nullptr)
	{
		return;
	}
	const FRotator Yaw(0.f, Controller->GetControlRotation().Yaw, 0.f);
	AddMovementInput(FRotationMatrix(Yaw).GetUnitAxis(EAxis::X), Axis.Y);
	AddMovementInput(FRotationMatrix(Yaw).GetUnitAxis(EAxis::Y), Axis.X);
}

void ACedarCharacter::UpdateCamera(float DeltaSeconds)
{
	const bool bAds = Weapons->IsAiming();
	const float TargetArm = bAds ? AdsArmLength : HipArmLength;
	const float TargetFov = bAds ? Weapons->GetSpec().AdsFov : HipFov;
	CameraBoom->TargetArmLength = FMath::FInterpTo(CameraBoom->TargetArmLength, TargetArm, DeltaSeconds, CameraBlendSpeed);
	UCameraComponent* Active = bFirstPerson ? FirstPersonCamera.Get() : ThirdPersonCamera.Get();
	Active->SetFieldOfView(FMath::FInterpTo(Active->FieldOfView, TargetFov, DeltaSeconds, CameraBlendSpeed));
}

void ACedarCharacter::SetFirstPerson(bool bEnable)
{
	bFirstPerson = bEnable;
	ThirdPersonCamera->SetActive(!bEnable);
	FirstPersonCamera->SetActive(bEnable);
	// Hide the head so it does not fill the first-person view; bots and shadows still see the full body.
	if (bEnable)
	{
		GetMesh()->HideBoneByName(HeadBone, EPhysBodyOp::PBO_None);
	}
	else
	{
		GetMesh()->UnHideBoneByName(HeadBone);
	}
}

float ACedarCharacter::ComputeAimAssistScale() const
{
	if (AimAssistStrength <= 0.f || Controller == nullptr)
	{
		return 1.f;
	}
	FVector Origin, Dir;
	GetAimRay(Origin, Dir);
	const ACedarTDMGameMode* Mode = GetWorld()->GetAuthGameMode<ACedarTDMGameMode>();
	if (Mode == nullptr)
	{
		return 1.f;
	}
	float Best = 1.f;
	const ACedarCharacter* BestTarget = nullptr;
	for (const ACedarCharacter* Other : Mode->GetSoldiers())   // at most ten soldiers, unlike a world iterator
	{
		if (Other == nullptr || Other == this || Other->IsDead() || Other->GetTeam() == Team)
		{
			continue;
		}
		const FVector ToChest = Other->GetActorLocation() - Origin;
		const float Dist = ToChest.Size();
		if (Dist > AimAssistRangeCm || Dist < KINDA_SMALL_NUMBER)
		{
			continue;
		}
		const float AngleDeg = FMath::RadiansToDegrees(FMath::Acos(FVector::DotProduct(Dir, ToChest / Dist)));
		const float Scale = AngleDeg < AimAssistConeDeg ? FMath::Lerp(AimAssistMinScale, 1.f, AngleDeg / AimAssistConeDeg) : 1.f;
		if (Scale < Best)
		{
			Best = Scale;
			BestTarget = Other;
		}
	}
	// Only assist toward an enemy the player can actually see (one trace, for the best candidate).
	FHitResult Hit;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(CedarAimAssist), false, this);
	if (BestTarget && GetWorld()->LineTraceSingleByChannel(Hit, Origin, BestTarget->GetActorLocation(), ECC_Visibility, Params)
		&& Hit.GetActor() != BestTarget)
	{
		Best = 1.f;
	}
	return FMath::Lerp(1.f, Best, AimAssistStrength);
}

void ACedarCharacter::ClearHeldInput()
{
	TouchAxis = FVector2D::ZeroVector;
	KeyForwardValue = KeyBackValue = KeyLeftValue = KeyRightValue = 0.f;
	Weapons->SetTriggerHeld(false);
	Weapons->SetAiming(false);
}

void ACedarCharacter::TouchMove(const FVector2D& Axis) { TouchAxis = Axis; }

void ACedarCharacter::TouchLook(const FVector2D& DeltaPixels)
{
	if (IsDead())
	{
		return;
	}
	const float Scale = LookSensitivity / PixelsPerSensitivityUnit * ComputeAimAssistScale()
		* (Weapons->IsAiming() ? Weapons->GetSpec().AdsFov / HipFov : 1.f);   // slower when zoomed
	AddControllerYawInput(DeltaPixels.X * Scale);
	AddControllerPitchInput(DeltaPixels.Y * Scale);
}

// Dead soldiers (ragdolling until respawn) ignore every action.
void ACedarCharacter::TouchFire(bool bPressed) { Weapons->SetTriggerHeld(bPressed && !IsDead()); }
void ACedarCharacter::TouchAim(bool bPressed) { Weapons->SetAiming(bPressed && !IsDead()); }
void ACedarCharacter::TouchCrouch() { if (!IsDead()) { bIsCrouched ? UnCrouch() : Crouch(); } }
void ACedarCharacter::TouchJump() { if (!IsDead()) { Jump(); } }
void ACedarCharacter::TouchReload() { if (!IsDead()) { Weapons->StartReload(); } }
void ACedarCharacter::TouchSwapWeapon() { if (!IsDead()) { Weapons->CycleGun(); } }
void ACedarCharacter::TouchKnife() { if (!IsDead()) { Weapons->QuickKnife(); } }
void ACedarCharacter::TouchToggleView() { if (!IsDead()) { SetFirstPerson(!bFirstPerson); } }

void ACedarCharacter::MouseYaw(float Value)
{
	if (!FMath::IsNearlyZero(Value))   // axis bindings tick every frame; skip the aim-assist query when idle
	{
		AddControllerYawInput(Value * MouseDegPerUnit * ComputeAimAssistScale());
	}
}
void ACedarCharacter::MousePitch(float Value) { AddControllerPitchInput(-Value * MouseDegPerUnit); }

void ACedarCharacter::SetupPlayerInputComponent(UInputComponent* Input)
{
	Super::SetupPlayerInputComponent(Input);
	// Plain key bindings for testing on the Mac; the phone uses UCedarTouchOverlay.
	// W/A/S/D are buttons, not 1D axes (BindAxisKey on them trips an engine ensure): track press and release.
	const TPair<FKey, float*> MoveKeys[] = { { EKeys::W, &KeyForwardValue }, { EKeys::S, &KeyBackValue },
		{ EKeys::A, &KeyLeftValue }, { EKeys::D, &KeyRightValue } };
	for (const TPair<FKey, float*>& K : MoveKeys)
	{
		float* Value = K.Value;
		FInputKeyBinding Press(FInputChord(K.Key), IE_Pressed);
		Press.KeyDelegate.GetDelegateForManualSet().BindLambda([Value]() { *Value = 1.f; });
		Input->KeyBindings.Add(Press);
		FInputKeyBinding Release(FInputChord(K.Key), IE_Released);
		Release.KeyDelegate.GetDelegateForManualSet().BindLambda([Value]() { *Value = 0.f; });
		Input->KeyBindings.Add(Release);
	}
	Input->BindAxisKey(EKeys::MouseX, this, &ACedarCharacter::MouseYaw);
	Input->BindAxisKey(EKeys::MouseY, this, &ACedarCharacter::MousePitch);
	Input->BindKey(EKeys::LeftMouseButton, IE_Pressed, this, &ACedarCharacter::FirePressed);
	Input->BindKey(EKeys::LeftMouseButton, IE_Released, this, &ACedarCharacter::FireReleased);
	Input->BindKey(EKeys::RightMouseButton, IE_Pressed, this, &ACedarCharacter::AimPressed);
	Input->BindKey(EKeys::RightMouseButton, IE_Released, this, &ACedarCharacter::AimReleased);
	Input->BindKey(EKeys::SpaceBar, IE_Pressed, this, &ACedarCharacter::TouchJump);
	Input->BindKey(EKeys::C, IE_Pressed, this, &ACedarCharacter::TouchCrouch);
	Input->BindKey(EKeys::R, IE_Pressed, this, &ACedarCharacter::TouchReload);
	Input->BindKey(EKeys::Q, IE_Pressed, this, &ACedarCharacter::TouchSwapWeapon);
	Input->BindKey(EKeys::E, IE_Pressed, this, &ACedarCharacter::TouchKnife);
	Input->BindKey(EKeys::V, IE_Pressed, this, &ACedarCharacter::TouchToggleView);
}
