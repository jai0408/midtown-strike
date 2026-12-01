#include "CedarCharacter.h"

#include "Animation/AnimInstance.h"
#include "Animation/AnimMontage.h"
#include "Animation/AnimSequence.h"
#include "Camera/CameraComponent.h"
#include "CedarAudioSubsystem.h"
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
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/PackageName.h"
#include "CedarSoldierAnimInstance.h"
#include "UObject/ConstructorHelpers.h"

namespace
{
	constexpr float HipArmLength = 280.f;
	constexpr float AdsArmLength = 155.f;
	constexpr float HipFov = 90.f;
	constexpr float CameraBlendSpeed = 12.f;
	constexpr float StandingHalfHeightCm = 88.f;
	constexpr float CrouchedHalfHeightCm = 60.f;
	constexpr float ProneHalfHeightCm = 36.f;
	constexpr float StandingEyeZ = 64.f;
	constexpr float CrouchedEyeZ = 36.f;
	constexpr float ProneEyeZ = 16.f;
	constexpr float HoldBlendSpeed = 10.f;
	constexpr float SpineBendStanding = 0.7f;        // share of aim pitch taken by the chest (rest by the arms)
	constexpr float SpineBendProne = 0.25f;          // lying down the chest can only lift a little           // arms blend between the clip and the two-hand hold
	constexpr float EyeForwardOfHeadCm = 12.f;
	constexpr float EyeAboveHeadCm = 5.f;
	constexpr float FirstPersonEyeFollowSpeed = 18.f;
	const FName HeadBone(TEXT("head"));
	constexpr float StandingBoomZ = 68.f;
	constexpr float CrouchedBoomZ = 42.f;
	constexpr float ProneBoomZ = 20.f;
	const FVector ShoulderOffset(0.f, 62.f, StandingBoomZ);       // over the right shoulder
	const FName DefaultAnimSlot(TEXT("DefaultSlot"));
	const FName TeamTintParam(TEXT("Paint Tint"));
	const FLinearColor AlphaTeamTint(0.22f, 0.52f, 0.90f, 1.f);
	const FLinearColor BravoTeamTint(0.88f, 0.18f, 0.14f, 1.f);
	const FLinearColor HitFlashTint(1.f, 0.85f, 0.35f, 1.f);
	constexpr float HitFlashDurationS = 0.14f;
	constexpr float DamageMarkerLifeS = 2.0f;
	constexpr float IdleSpeedThresholdCmS = 25.f;
	constexpr float ActionMoveThresholdCmS = 40.f;
	constexpr float ActionCancelSpeedCmS = 60.f;
	constexpr float WalkCycleSpeedThresholdCmS = 320.f;
	constexpr float RefWalkCycleSpeedCmS = 260.f;
	constexpr float RefJogCycleSpeedCmS = 460.f;
	constexpr float DirHysteresisDeg = 10.f;
	constexpr float PixelsPerSensitivityUnit = 100.f;
	constexpr float AimAssistConeDeg = 4.f;              // slow the crosshair within this angle of an enemy
	constexpr float AimAssistMinScale = 0.55f;
	constexpr float AimAssistRangeCm = 4500.f;
	constexpr float MouseDegPerUnit = 1.f;
	constexpr float RecoilToPitchInput = 0.5f;           // AddPitchInput scales by the controller's pitch scale
	constexpr float WalkSpeed = 520.f;
	constexpr float AdsWalkSpeed = 310.f;
	constexpr float CrouchSpeed = 260.f;
	constexpr float ProneSpeed = 60.f;               // a real army crawl; matches the Mixamo crawl's ~50 cm/s pull
	constexpr float RefCrawlCycleSpeedCmS = 50.f;    // ground speed at which the crawl clip plays at rate 1
	constexpr float ProneMeshLiftCm = 5.f;           // retargeted shins/toes sit ~0-5 cm above the root: keep skin out of the ground
	constexpr float ProneGroundProbeCm = 80.f;       // ground samples ahead (head) and behind (feet) of the pelvis
	constexpr float ProneMaxPitchDeg = 25.f;
	constexpr float ProneAlignBlendSpeed = 6.f;
	constexpr float ProneTurnRateDegS = 70.f;        // stick left/right while prone turns the soldier in place
	constexpr float ProneTurnAnimThreshold = 0.3f;   // stick deflection that plays the prone turn clip
	constexpr int32 DirIdxRight = 2;                 // indices into DirSuffixes
	constexpr int32 DirIdxLeft = 6;

	// Drop-in asset paths for optional Fab / retargeted crouch and prone animations on SK_Mannequin.
	constexpr const TCHAR* AnimPath_RifleCrouchIdle = TEXT("/Game/Characters/Mannequins/Anims/Rifle/Crouch/MF_Rifle_Crouch_Idle");
	constexpr const TCHAR* AnimPath_RifleCrouchWalkPrefix = TEXT("/Game/Characters/Mannequins/Anims/Rifle/Crouch/MF_Rifle_Crouch_Walk_");
	constexpr const TCHAR* AnimPath_PistolCrouchIdle = TEXT("/Game/Characters/Mannequins/Anims/Pistol/Crouch/MF_Pistol_Crouch_Idle");
	constexpr const TCHAR* AnimPath_PistolCrouchWalkPrefix = TEXT("/Game/Characters/Mannequins/Anims/Pistol/Crouch/MF_Pistol_Crouch_Walk_");
	constexpr const TCHAR* AnimPath_RifleProneIdle = TEXT("/Game/Characters/Mannequins/Anims/Rifle/Prone/MF_Rifle_Prone_Idle");
	constexpr const TCHAR* AnimPath_RifleProneCrawlPrefix = TEXT("/Game/Characters/Mannequins/Anims/Rifle/Prone/MF_Rifle_Prone_Crawl_");
	constexpr const TCHAR* AnimPath_PistolProneIdle = TEXT("/Game/Characters/Mannequins/Anims/Pistol/Prone/MF_Pistol_Prone_Idle");
	constexpr const TCHAR* AnimPath_PistolProneCrawlPrefix = TEXT("/Game/Characters/Mannequins/Anims/Pistol/Prone/MF_Pistol_Prone_Crawl_");
	constexpr const TCHAR* AnimPath_RifleProneReload = TEXT("/Game/Characters/Mannequins/Anims/Rifle/Prone/MF_Rifle_Prone_Reload");
	constexpr const TCHAR* AnimPath_PistolProneReload = TEXT("/Game/Characters/Mannequins/Anims/Pistol/Prone/MF_Pistol_Prone_Reload");

	const TCHAR* DirSuffixes[] = {
		TEXT("Fwd"), TEXT("Fwd_Right"), TEXT("Right"), TEXT("Bwd_Right"),
		TEXT("Bwd"), TEXT("Bwd_Left"), TEXT("Left"), TEXT("Fwd_Left")
	};
	static_assert(UE_ARRAY_COUNT(DirSuffixes) == static_cast<int32>(ECedarMoveDir::Count), "one suffix per direction");

	UAnimSequence* LoadOptionalAnim(const TCHAR* Path)
	{
		if (Path == nullptr || !FPackageName::DoesPackageExist(Path))
		{
			return nullptr;   // skip unimported drop-in paths cleanly with zero CDO finder errors
		}
		ConstructorHelpers::FObjectFinder<UAnimSequence> Finder(Path);
		return Finder.Succeeded() ? Finder.Object : nullptr;
	}

	void LoadDirectionalAnims(const TCHAR* Prefix, TArray<TObjectPtr<UAnimSequence>>& OutArray)
	{
		OutArray.SetNum(static_cast<int32>(ECedarMoveDir::Count));
		for (int32 i = 0; i < static_cast<int32>(ECedarMoveDir::Count); ++i)
		{
			const FString Path = FString::Printf(TEXT("%s%s"), Prefix, DirSuffixes[i]);
			OutArray[i] = LoadOptionalAnim(*Path);
		}
	}
}

ACedarCharacter::ACedarCharacter()
{
	PrimaryActorTick.bCanEverTick = true;
	bUseControllerRotationYaw = true;        // shooters strafe: the body faces where the soldier aims
	GetCharacterMovement()->bOrientRotationToMovement = false;
	// AI MoveToLocation sets velocity directly unless acceleration-driven path following is on;
	// ABP_Unarmed checks GetCurrentAcceleration() != 0, so without this bots slide in idle pose.
	GetCharacterMovement()->GetNavMovementProperties()->bUseAccelerationForPaths = true;
	GetCharacterMovement()->MaxWalkSpeed = WalkSpeed;
	GetCharacterMovement()->MaxWalkSpeedCrouched = CrouchSpeed;
	GetCharacterMovement()->SetCrouchedHalfHeight(CrouchedHalfHeightCm);
	GetCharacterMovement()->NavAgentProps.bCanCrouch = true;
	GetCharacterMovement()->bUseRVOAvoidance = true;   // ten soldiers must not shove each other through doors
	CrouchedEyeHeight = CrouchedEyeZ;
	DefaultCapsuleHalfHeight = GetCapsuleComponent()->GetUnscaledCapsuleHalfHeight();
	if (DefaultCapsuleHalfHeight < StandingHalfHeightCm)
	{
		DefaultCapsuleHalfHeight = StandingHalfHeightCm;
	}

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

	// Attach FirstPersonCamera to the capsule rather than the head bone so idle breathing never shakes the aim.
	FirstPersonCamera = CreateDefaultSubobject<UCameraComponent>(TEXT("FirstPersonCamera"));
	FirstPersonCamera->SetupAttachment(RootComponent);
	FirstPersonCamera->SetRelativeLocation(FVector(0.f, 0.f, StandingEyeZ));
	FirstPersonCamera->bUsePawnControlRotation = true;
	FirstPersonCamera->SetAutoActivate(false);

	Health = CreateDefaultSubobject<UCedarHealthComponent>(TEXT("Health"));
	Weapons = CreateDefaultSubobject<UCedarWeaponComponent>(TEXT("Weapons"));

	// Load non-additive UE5 mannequin sequences for two-handed rifle/pistol locomotion, reloads, equips, and melee.
	RifleIdleAdsAnim = LoadOptionalAnim(TEXT("/Game/Characters/Mannequins/Anims/Rifle/MF_Rifle_Idle_ADS"));
	RifleReloadAnim = LoadOptionalAnim(TEXT("/Game/Characters/Mannequins/Anims/Rifle/MM_Rifle_Reload"));
	RifleEquipAnim = LoadOptionalAnim(TEXT("/Game/Characters/Mannequins/Anims/Rifle/MM_Rifle_Equip"));
	RifleJumpFallAnim = LoadOptionalAnim(TEXT("/Game/Characters/Mannequins/Anims/Rifle/Jump/MM_Rifle_Jump_Fall_Loop"));
	LoadDirectionalAnims(TEXT("/Game/Characters/Mannequins/Anims/Rifle/Jog/MF_Rifle_Jog_"), RifleJogAnims);
	LoadDirectionalAnims(TEXT("/Game/Characters/Mannequins/Anims/Rifle/Walk/MF_Rifle_Walk_"), RifleWalkAnims);

	PistolIdleAdsAnim = LoadOptionalAnim(TEXT("/Game/Characters/Mannequins/Anims/Pistol/MF_Pistol_Idle_ADS"));
	PistolReloadAnim = LoadOptionalAnim(TEXT("/Game/Characters/Mannequins/Anims/Pistol/MM_Pistol_Reload"));
	PistolEquipAnim = LoadOptionalAnim(TEXT("/Game/Characters/Mannequins/Anims/Pistol/MM_Pistol_Equip"));
	PistolJumpFallAnim = LoadOptionalAnim(TEXT("/Game/Characters/Mannequins/Anims/Pistol/Jump/MM_Pistol_Jump_Fall_Loop"));
	LoadDirectionalAnims(TEXT("/Game/Characters/Mannequins/Anims/Pistol/Jog/MF_Pistol_Jog_"), PistolJogAnims);
	LoadDirectionalAnims(TEXT("/Game/Characters/Mannequins/Anims/Pistol/Walk/MF_Pistol_Walk_"), PistolWalkAnims);

	DefaultMeshRelativeZ = GetMesh()->GetRelativeLocation().Z;

	KnifeAttackAnim = LoadOptionalAnim(TEXT("/Game/Characters/Mannequins/Anims/Unarmed/Attack/MM_Attack_02"));

	// Optional crouch & prone locomotion animations (drop into the paths at the top of this file).
	RifleCrouchIdleAnim = LoadOptionalAnim(AnimPath_RifleCrouchIdle);
	LoadDirectionalAnims(AnimPath_RifleCrouchWalkPrefix, RifleCrouchWalkAnims);
	PistolCrouchIdleAnim = LoadOptionalAnim(AnimPath_PistolCrouchIdle);
	LoadDirectionalAnims(AnimPath_PistolCrouchWalkPrefix, PistolCrouchWalkAnims);
	RifleProneIdleAnim = LoadOptionalAnim(AnimPath_RifleProneIdle);
	LoadDirectionalAnims(AnimPath_RifleProneCrawlPrefix, RifleProneCrawlAnims);
	PistolProneIdleAnim = LoadOptionalAnim(AnimPath_PistolProneIdle);
	LoadDirectionalAnims(AnimPath_PistolProneCrawlPrefix, PistolProneCrawlAnims);
	RifleProneReloadAnim = LoadOptionalAnim(AnimPath_RifleProneReload);
	PistolProneReloadAnim = LoadOptionalAnim(AnimPath_PistolProneReload);
}

void ACedarCharacter::InitSoldier(ECedarTeam InTeam, const FCedarSoldierLook& Look)
{
	Team = InTeam;
	if (Look.Mesh)
	{
		GetMesh()->SetSkeletalMesh(Look.Mesh);
	}
	// Native instance (not Look.AnimClass / ABP_Unarmed): plays the same DefaultSlot clips, then solves both arms
	// onto the weapon so every clip holds the gun the same way.
	GetMesh()->SetAnimInstanceClass(UCedarSoldierAnimInstance::StaticClass());
	if (UAnimInstance* Anim = GetMesh()->GetAnimInstance())
	{
		Anim->SetRootMotionMode(ERootMotionMode::IgnoreRootMotion);
	}
	InitTeamMaterials();
	Weapons->InitLoadout(Look.WeaponMeshes);
	Health->OnDeath.AddUObject(this, &ACedarCharacter::HandleDeath);
}

void ACedarCharacter::InitTeamMaterials()
{
	BodyMaterials.Reset();
	USkeletalMeshComponent* MeshComp = GetMesh();
	if (MeshComp == nullptr)
	{
		return;
	}
	const int32 MatCount = MeshComp->GetNumMaterials();
	for (int32 i = 0; i < MatCount; ++i)
	{
		if (UMaterialInstanceDynamic* Mid = MeshComp->CreateAndSetMaterialInstanceDynamic(i))
		{
			BodyMaterials.Add(Mid);
		}
	}
	ApplyTeamTint(Team == ECedarTeam::Bravo ? BravoTeamTint : AlphaTeamTint);
}

void ACedarCharacter::ApplyTeamTint(const FLinearColor& Tint)
{
	for (UMaterialInstanceDynamic* Mid : BodyMaterials)
	{
		if (Mid)
		{
			Mid->SetVectorParameterValue(TeamTintParam, Tint);
		}
	}
}

bool ACedarCharacter::IsDead() const
{
	return Health == nullptr || Health->IsDead();
}

bool ACedarCharacter::IsSniperScoped() const
{
	return Weapons && Weapons->IsAiming() && Weapons->GetCurrent() == ECedarWeapon::Sniper;
}

bool ACedarCharacter::HasTwoHandedStance() const
{
	return Weapons && Weapons->GetCurrent() != ECedarWeapon::Knife;
}

bool ACedarCharacter::IsTouchAiming() const
{
	return Weapons && Weapons->IsAiming();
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
	const double Now = GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0;
	if (!IsDead())
	{
		HitFlashRemaining = HitFlashDurationS;
		ApplyTeamTint(HitFlashTint);
		if (IsPlayerControlled())
		{
			LastDamagedTime = Now;
			if (Attacker)
			{
				RecentDamage.Add({ Attacker->GetActorLocation(), Now, Damage });
				RecentDamage.RemoveAll([Now](const FCedarDamageMarker& M) { return Now - M.Time > DamageMarkerLifeS; });
			}
			if (UCedarAudioSubsystem* Audio = GetWorld()->GetSubsystem<UCedarAudioSubsystem>())
			{
				Audio->Play2D(ECedarSound::PlayerHurt, 0.75f, FMath::FRandRange(0.92f, 1.08f));
			}
		}
	}
	Health->ApplyHit(Damage, bHeadshot, InstigatorController);
	if (ACedarTDMGameMode* Mode = GetWorld()->GetAuthGameMode<ACedarTDMGameMode>())
	{
		Mode->ReportDamage(this, Attacker);
	}
}

void ACedarCharacter::HandleDeath(AController* Killer, bool bHeadshot)
{
	Stance = ECedarStance::Standing;
	StopActionAnim();
	if (UAnimInstance* Anim = GetMesh() ? GetMesh()->GetAnimInstance() : nullptr)
	{
		if (ActiveLocoMontage.IsValid())
		{
			Anim->Montage_Stop(0.05f, ActiveLocoMontage.Get());
		}
	}
	ActiveLocoMontage.Reset();
	if (GetMesh() && GetMesh()->bOwnerNoSee)
	{
		GetMesh()->SetOwnerNoSee(false);
	}
	Weapons->SetTriggerHeld(false);
	Weapons->SetAiming(false);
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
	UpdateHitFlash(DeltaSeconds);
	ApplyMoveInput();
	UpdateProneGroundAlign(DeltaSeconds);
	UpdateMovementSpeed();
	UpdateWeaponStance();
	UpdateWeaponHold(DeltaSeconds);
	if (IsPlayerControlled())
	{
		UpdateCamera(DeltaSeconds);
	}
}

void ACedarCharacter::UpdateHitFlash(float DeltaSeconds)
{
	if (HitFlashRemaining <= 0.f)
	{
		return;
	}
	HitFlashRemaining -= DeltaSeconds;
	if (HitFlashRemaining <= 0.f)
	{
		HitFlashRemaining = 0.f;
		ApplyTeamTint(Team == ECedarTeam::Bravo ? BravoTeamTint : AlphaTeamTint);
	}
}

bool ACedarCharacter::IsPlayingActionAnim() const
{
	const UAnimInstance* Anim = GetMesh() ? GetMesh()->GetAnimInstance() : nullptr;
	return Anim && ActiveActionMontage.IsValid() && Anim->Montage_IsPlaying(ActiveActionMontage.Get());
}

void ACedarCharacter::PlayActionMontage(UAnimSequence* Seq, float PlayRate, float BlendTime, bool bIsKnife)
{
	UAnimInstance* Anim = GetMesh() ? GetMesh()->GetAnimInstance() : nullptr;
	if (Anim == nullptr || Seq == nullptr || IsDead())
	{
		return;
	}
	if (ActiveLocoMontage.IsValid())
	{
		Anim->Montage_Stop(BlendTime, ActiveLocoMontage.Get());
		ActiveLocoMontage.Reset();
	}
	bActionIsKnife = bIsKnife;
	if (TObjectPtr<UAnimMontage>* Found = CachedOneShotMontages.Find(Seq); Found && IsValid(*Found))
	{
		Anim->Montage_Play(Found->Get(), PlayRate, EMontagePlayReturnType::MontageLength, 0.f, true);
		ActiveActionMontage = Found->Get();
		return;
	}
	UAnimMontage* Created = Anim->PlaySlotAnimationAsDynamicMontage(Seq, DefaultAnimSlot, BlendTime, BlendTime, PlayRate, 1);
	if (Created)
	{
		CachedOneShotMontages.Add(Seq, Created);
		ActiveActionMontage = Created;
	}
}

void ACedarCharacter::PlayReloadAnim(ECedarWeapon Weapon, float DurationS)
{
	// Skip full-body reload montages while moving or airborne so legs never freeze into a skate.
	if (GetVelocity().Size2D() >= ActionMoveThresholdCmS || GetCharacterMovement()->IsFalling())
	{
		return;
	}
	UAnimSequence* Seq = (Weapon == ECedarWeapon::Pistol) ? PistolReloadAnim.Get() : RifleReloadAnim.Get();
	if (Stance == ECedarStance::Prone)
	{
		Seq = (Weapon == ECedarWeapon::Pistol) ? PistolProneReloadAnim.Get() : RifleProneReloadAnim.Get();
	}
	if (Seq == nullptr)
	{
		return;
	}
	const float SeqLen = Seq->GetPlayLength();
	const float Rate = (DurationS > 0.1f && SeqLen > 0.1f) ? (SeqLen / DurationS) : 1.f;
	PlayActionMontage(Seq, Rate, 0.12f, false);
}

void ACedarCharacter::PlayEquipAnim(ECedarWeapon Weapon)
{
	if (Weapon == ECedarWeapon::Knife)
	{
		StopActionAnim();
		return;
	}
	if (Stance == ECedarStance::Prone)
	{
		return;   // the equip clip is a standing full-body clip: it would stand a prone soldier up
	}
	if (GetVelocity().Size2D() >= ActionMoveThresholdCmS || GetCharacterMovement()->IsFalling())
	{
		return;
	}
	UAnimSequence* Seq = (Weapon == ECedarWeapon::Pistol) ? PistolEquipAnim.Get() : RifleEquipAnim.Get();
	PlayActionMontage(Seq, 1.35f, 0.10f, false);
}

void ACedarCharacter::PlayKnifeAnim()
{
	if (Stance == ECedarStance::Prone)
	{
		return;   // standing slash clip; the knife still hits, the prone body just stays down
	}
	PlayActionMontage(KnifeAttackAnim.Get(), 1.5f, 0.08f, true);
}

void ACedarCharacter::StopActionAnim()
{
	UAnimInstance* Anim = GetMesh() ? GetMesh()->GetAnimInstance() : nullptr;
	if (Anim && ActiveActionMontage.IsValid())
	{
		Anim->Montage_Stop(0.10f, ActiveActionMontage.Get());
	}
	ActiveActionMontage.Reset();
	bActionIsKnife = false;
}

ECedarMoveDir ACedarCharacter::ComputeMoveDir(const FVector& Velocity)
{
	const FVector LocalVel = GetActorRotation().UnrotateVector(Velocity);
	const float AngleDeg = FMath::RadiansToDegrees(FMath::Atan2(LocalVel.Y, LocalVel.X));
	const float LastCenterDeg = static_cast<float>(LastMoveDir) * 45.f;
	if (FMath::Abs(FMath::FindDeltaAngleDegrees(AngleDeg, LastCenterDeg)) <= 22.5f + DirHysteresisDeg)
	{
		return LastMoveDir;
	}
	const float Wrapped = FMath::Fmod(AngleDeg + 360.f, 360.f);
	const int32 Sector = FMath::RoundToInt(Wrapped / 45.f) % static_cast<int32>(ECedarMoveDir::Count);
	LastMoveDir = static_cast<ECedarMoveDir>(Sector);
	return LastMoveDir;
}

void ACedarCharacter::UpdateWeaponStance()
{
	UAnimInstance* Anim = GetMesh() ? GetMesh()->GetAnimInstance() : nullptr;
	if (Anim == nullptr || Weapons == nullptr)
	{
		return;
	}
	Anim->SetRootMotionMode(ERootMotionMode::IgnoreRootMotion);

	const float Speed2D = GetVelocity().Size2D();
	const bool bFalling = GetCharacterMovement()->IsFalling();
	if (IsPlayingActionAnim() && !bActionIsKnife && (Speed2D >= ActionCancelSpeedCmS || bFalling))
	{
		StopActionAnim();
	}

	const ECedarWeapon Current = Weapons->GetCurrent();
	const bool bKnifeStanding = Current == ECedarWeapon::Knife && Stance != ECedarStance::Prone;
	if (IsPlayingActionAnim() || bKnifeStanding)
	{
		if (ActiveLocoMontage.IsValid())
		{
			Anim->Montage_Stop(0.12f, ActiveLocoMontage.Get());
			ActiveLocoMontage.Reset();
		}
		return;
	}

	const bool bPistol = (Current == ECedarWeapon::Pistol);
	const bool bWalk = Weapons->IsAiming() || bIsCrouched || Speed2D < WalkCycleSpeedThresholdCmS;
	UAnimSequence* DesiredSeq = nullptr;
	float PlayRate = 1.f;
	bool bMovingCycle = false;

	if (bFalling)
	{
		DesiredSeq = bPistol ? PistolJumpFallAnim.Get() : RifleJumpFallAnim.Get();
	}
	else if (Speed2D < IdleSpeedThresholdCmS)
	{
		if (Stance == ECedarStance::Prone)
		{
			const TArray<TObjectPtr<UAnimSequence>>& ProneSet = bPistol ? PistolProneCrawlAnims : RifleProneCrawlAnims;
			const int32 TurnIdx = ProneTurnInput > ProneTurnAnimThreshold ? DirIdxRight
				: (ProneTurnInput < -ProneTurnAnimThreshold ? DirIdxLeft : INDEX_NONE);
			DesiredSeq = ProneSet.IsValidIndex(TurnIdx) ? ProneSet[TurnIdx].Get() : nullptr;
			if (DesiredSeq == nullptr)
			{
				DesiredSeq = bPistol ? PistolProneIdleAnim.Get() : RifleProneIdleAnim.Get();
			}
		}
		else if (bIsCrouched)
		{
			DesiredSeq = bPistol ? PistolCrouchIdleAnim.Get() : RifleCrouchIdleAnim.Get();
		}
		if (DesiredSeq == nullptr)
		{
			DesiredSeq = bPistol ? PistolIdleAdsAnim.Get() : RifleIdleAdsAnim.Get();
		}
	}
	else
	{
		bMovingCycle = true;
		const ECedarMoveDir Dir = ComputeMoveDir(GetVelocity());
		const int32 DirIdx = static_cast<int32>(Dir);
		if (Stance == ECedarStance::Prone)
		{
			const TArray<TObjectPtr<UAnimSequence>>& ProneSet = bPistol ? PistolProneCrawlAnims : RifleProneCrawlAnims;
			DesiredSeq = ProneSet.IsValidIndex(DirIdx) ? ProneSet[DirIdx].Get() : nullptr;
		}
		else if (bIsCrouched)
		{
			const TArray<TObjectPtr<UAnimSequence>>& CrouchSet = bPistol ? PistolCrouchWalkAnims : RifleCrouchWalkAnims;
			DesiredSeq = CrouchSet.IsValidIndex(DirIdx) ? CrouchSet[DirIdx].Get() : nullptr;
		}
		if (DesiredSeq == nullptr)
		{
			const TArray<TObjectPtr<UAnimSequence>>& Set = bPistol
				? (bWalk ? PistolWalkAnims : PistolJogAnims)
				: (bWalk ? RifleWalkAnims : RifleJogAnims);
			DesiredSeq = Set.IsValidIndex(DirIdx) ? Set[DirIdx].Get() : nullptr;
		}
		const float RefCycleSpeed = (Stance == ECedarStance::Prone) ? RefCrawlCycleSpeedCmS
			: (bWalk ? RefWalkCycleSpeedCmS : RefJogCycleSpeedCmS);
		PlayRate = FMath::Clamp(Speed2D / RefCycleSpeed, 0.6f, 1.4f);
	}

	if (DesiredSeq == nullptr)
	{
		return;
	}

	TObjectPtr<UAnimMontage>* Found = CachedLoopMontages.Find(DesiredSeq);
	UAnimMontage* DesiredMontage = Found ? Found->Get() : nullptr;
	if (IsValid(DesiredMontage) && ActiveLocoMontage.Get() == DesiredMontage && Anim->Montage_IsPlaying(DesiredMontage))
	{
		Anim->Montage_SetPlayRate(DesiredMontage, PlayRate);
		return;
	}

	float SyncPos = 0.f;
	if (bMovingCycle && ActiveLocoMontage.IsValid() && Anim->Montage_IsPlaying(ActiveLocoMontage.Get()))
	{
		const float PrevLen = ActiveLocoMontage->GetPlayLength();
		const float PrevPos = Anim->Montage_GetPosition(ActiveLocoMontage.Get());
		if (PrevLen > KINDA_SMALL_NUMBER && IsValid(DesiredMontage) && DesiredMontage->GetPlayLength() > KINDA_SMALL_NUMBER)
		{
			SyncPos = (PrevPos / PrevLen) * DesiredMontage->GetPlayLength();
		}
	}

	if (IsValid(DesiredMontage))
	{
		Anim->Montage_Play(DesiredMontage, PlayRate, EMontagePlayReturnType::MontageLength, SyncPos, true);
		ActiveLocoMontage = DesiredMontage;
		return;
	}

	UAnimMontage* Created = Anim->PlaySlotAnimationAsDynamicMontage(DesiredSeq, DefaultAnimSlot, 0.14f, 0.14f, PlayRate, 999);
	if (Created)
	{
		CachedLoopMontages.Add(DesiredSeq, Created);
		ActiveLocoMontage = Created;
	}
}

void ACedarCharacter::ApplyMoveInput()
{
	const FVector2D KeyAxis(KeyRightValue - KeyLeftValue, KeyForwardValue - KeyBackValue);
	const FVector2D Axis = TouchAxis.IsNearlyZero() ? KeyAxis : TouchAxis;
	ProneTurnInput = 0.f;
	if (Axis.IsNearlyZero() || Controller == nullptr)
	{
		return;
	}
	const FRotator Yaw(0.f, Controller->GetControlRotation().Yaw, 0.f);
	AddMovementInput(FRotationMatrix(Yaw).GetUnitAxis(EAxis::X), Axis.Y);
	if (Stance == ECedarStance::Prone)
	{
		// Nobody crawls sideways well: left/right turns the soldier (and the view) in place instead.
		ProneTurnInput = Axis.X;
		FRotator Control = Controller->GetControlRotation();
		Control.Yaw += Axis.X * ProneTurnRateDegS * GetWorld()->GetDeltaSeconds();
		Controller->SetControlRotation(Control);
		return;
	}
	AddMovementInput(FRotationMatrix(Yaw).GetUnitAxis(EAxis::Y), Axis.X);
}

void ACedarCharacter::UpdateMovementSpeed()
{
	if (Stance == ECedarStance::Prone)
	{
		GetCharacterMovement()->MaxWalkSpeed = ProneSpeed;
		return;
	}
	const bool bAds = Weapons && Weapons->IsAiming();
	GetCharacterMovement()->MaxWalkSpeed = bAds ? AdsWalkSpeed : WalkSpeed;
}

void ACedarCharacter::OnStartCrouch(float HalfHeightAdjust, float ScaledHalfHeightAdjust)
{
	Super::OnStartCrouch(HalfHeightAdjust, ScaledHalfHeightAdjust);
	Stance = ECedarStance::Crouching;
}

void ACedarCharacter::OnEndCrouch(float HalfHeightAdjust, float ScaledHalfHeightAdjust)
{
	Super::OnEndCrouch(HalfHeightAdjust, ScaledHalfHeightAdjust);
	if (Stance == ECedarStance::Crouching)
	{
		Stance = ECedarStance::Standing;
	}
}

void ACedarCharacter::UpdateWeaponHold(float DeltaSeconds)
{
	UCedarSoldierAnimInstance* Soldier = GetMesh() ? Cast<UCedarSoldierAnimInstance>(GetMesh()->GetAnimInstance()) : nullptr;
	if (Soldier == nullptr || Weapons == nullptr)
	{
		return;
	}
	const ECedarWeapon Current = Weapons->GetCurrent();
	// Reload / equip clips animate the arms themselves; hand them back to the clip while they play.
	const float TargetAlpha = (IsDead() || IsPlayingActionAnim()) ? 0.f : 1.f;
	HoldAlpha = FMath::FInterpTo(HoldAlpha, TargetAlpha, DeltaSeconds, HoldBlendSpeed);

	FCedarHoldRequest Request;
	Request.Style = (Current == ECedarWeapon::Knife) ? ECedarHoldStyle::None
		: (Current == ECedarWeapon::Pistol ? ECedarHoldStyle::Pistol : ECedarHoldStyle::LongGun);
	Request.AimWorld = Weapons->GetHoldAim().Quaternion();
	Request.ForegripCm = Weapons->GetForegripCm();
	Request.Alpha = HoldAlpha;
	Request.SpineBendShare = (Stance == ECedarStance::Prone) ? SpineBendProne : SpineBendStanding;
	if (bFirstPerson && bFirstPersonEyeValid && IsPlayerControlled())
	{
		// First person: the gun is placed for the view and the right hand reaches for it.
		Request.bRightHandWorld = Weapons->GetFirstPersonRightHand(FirstPersonEye, Weapons->IsAiming(), Request.RightHandWorld);
	}
	Soldier->SetHold(Request);
}

float ACedarCharacter::ProbeGroundZ(const FVector& At) const
{
	const UWorld* World = GetWorld();
	if (World == nullptr)
	{
		return At.Z;
	}
	FHitResult Hit;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(CedarProneGround), false, this);
	const FVector Start = At + FVector(0.f, 0.f, ProneGroundProbeCm);
	const FVector End = At - FVector(0.f, 0.f, ProneGroundProbeCm * 2.f);
	return World->LineTraceSingleByChannel(Hit, Start, End, ECC_Visibility, Params) ? Hit.ImpactPoint.Z : At.Z;
}

void ACedarCharacter::UpdateProneGroundAlign(float DeltaSeconds)
{
	USkeletalMeshComponent* Body = GetMesh();
	if (Body == nullptr)
	{
		return;
	}
	float TargetPitch = 0.f;
	if (Stance == ECedarStance::Prone)
	{
		// The lying body spans ~1.7 m: tilt it to the slope between the ground under the head and under the feet.
		const FVector Fwd = GetActorForwardVector().GetSafeNormal2D();
		const FVector Base = GetActorLocation() - FVector(0.f, 0.f, GetCapsuleComponent()->GetScaledCapsuleHalfHeight());
		const float FrontZ = ProbeGroundZ(Base + Fwd * ProneGroundProbeCm);
		const float BackZ = ProbeGroundZ(Base - Fwd * ProneGroundProbeCm);
		TargetPitch = FMath::Clamp(FMath::RadiansToDegrees(FMath::Atan2(FrontZ - BackZ, 2.f * ProneGroundProbeCm)),
			-ProneMaxPitchDeg, ProneMaxPitchDeg);
	}
	ProneGroundPitch = FMath::FInterpTo(ProneGroundPitch, TargetPitch, DeltaSeconds, ProneAlignBlendSpeed);
	if (Stance != ECedarStance::Prone && FMath::IsNearlyZero(ProneGroundPitch, 0.01f))
	{
		ProneGroundPitch = 0.f;
	}
	// Mesh faces the capsule's +X after its -90 yaw; pitch about the capsule's right axis (nose up = positive).
	const FQuat Rel = FQuat(FRotator(ProneGroundPitch, 0.f, 0.f)) * FQuat(FRotator(0.f, -90.f, 0.f));
	if (!Body->GetRelativeRotation().Quaternion().Equals(Rel, 1e-4f))
	{
		Body->SetRelativeRotation(Rel);
	}
}

bool ACedarCharacter::CanFitCapsuleHalfHeight(float TargetHalfHeight) const
{
	const UWorld* World = GetWorld();
	const UCapsuleComponent* Cap = GetCapsuleComponent();
	if (World == nullptr || Cap == nullptr)
	{
		return false;
	}
	const float CurrentHalfHeight = Cap->GetUnscaledCapsuleHalfHeight();
	const float Radius = Cap->GetUnscaledCapsuleRadius();
	const float SafeTarget = FMath::Max(TargetHalfHeight, Radius + 1.f);
	const float Delta = SafeTarget - CurrentHalfHeight;
	if (Delta <= KINDA_SMALL_NUMBER)
	{
		return true;
	}
	const FVector TestCenter = GetActorLocation() + FVector(0.f, 0.f, Delta);
	FCollisionQueryParams Params(SCENE_QUERY_STAT(CedarStanceFit), false, this);
	return !World->OverlapBlockingTestByChannel(TestCenter, FQuat::Identity, Cap->GetCollisionObjectType(),
		FCollisionShape::MakeCapsule(Radius, SafeTarget), Params);
}

bool ACedarCharacter::ApplyCapsuleHalfHeight(float TargetHalfHeight)
{
	UCapsuleComponent* Cap = GetCapsuleComponent();
	if (Cap == nullptr)
	{
		return false;
	}
	const float CurrentHalfHeight = Cap->GetUnscaledCapsuleHalfHeight();
	const float SafeTarget = FMath::Max(TargetHalfHeight, Cap->GetUnscaledCapsuleRadius() + 1.f);
	const float Delta = SafeTarget - CurrentHalfHeight;
	if (Delta > KINDA_SMALL_NUMBER && !CanFitCapsuleHalfHeight(SafeTarget))
	{
		return false;
	}
	if (FMath::Abs(Delta) > KINDA_SMALL_NUMBER)
	{
		AddActorWorldOffset(FVector(0.f, 0.f, Delta), false);
		Cap->SetCapsuleHalfHeight(SafeTarget, true);
	}
	return true;
}

bool ACedarCharacter::EnterProne()
{
	if (Stance == ECedarStance::Prone || GetCharacterMovement()->IsFalling())
	{
		return Stance == ECedarStance::Prone;
	}
	if (bIsCrouched)
	{
		bIsCrouched = false;
		GetCharacterMovement()->bWantsToCrouch = false;
	}
	if (!ApplyCapsuleHalfHeight(ProneHalfHeightCm))
	{
		return false;
	}
	Stance = ECedarStance::Prone;
	BaseEyeHeight = ProneEyeZ;
	const float SafeHalfHeight = GetCapsuleComponent()->GetUnscaledCapsuleHalfHeight();
	if (GetMesh())
	{
		// Keep feet grounded against the smaller capsule bottom until dedicated prone animations are imported.
		const float MeshZ = DefaultMeshRelativeZ + (DefaultCapsuleHalfHeight - SafeHalfHeight) + ProneMeshLiftCm;
		GetMesh()->SetRelativeLocationAndRotation(FVector(0.f, 0.f, MeshZ), FRotator(0.f, -90.f, 0.f));
	}
	UpdateMovementSpeed();
	return true;
}

bool ACedarCharacter::ExitProne(ECedarStance TargetStance)
{
	if (Stance != ECedarStance::Prone)
	{
		return true;
	}
	const float TargetHeight = (TargetStance == ECedarStance::Crouching) ? CrouchedHalfHeightCm : DefaultCapsuleHalfHeight;
	if (!ApplyCapsuleHalfHeight(TargetHeight))
	{
		return false;
	}
	if (GetMesh())
	{
		const float SafeHalfHeight = GetCapsuleComponent()->GetUnscaledCapsuleHalfHeight();
		const float MeshZ = DefaultMeshRelativeZ + (DefaultCapsuleHalfHeight - SafeHalfHeight);
		GetMesh()->SetRelativeLocationAndRotation(FVector(0.f, 0.f, MeshZ), FRotator(0.f, -90.f, 0.f));
	}
	Stance = ECedarStance::Standing;
	BaseEyeHeight = StandingEyeZ;
	if (TargetStance == ECedarStance::Crouching)
	{
		bIsCrouched = true;
		GetCharacterMovement()->bWantsToCrouch = true;
		Stance = ECedarStance::Crouching;
		BaseEyeHeight = CrouchedEyeZ;
	}
	UpdateMovementSpeed();
	return true;
}

bool ACedarCharacter::SetStance(ECedarStance Desired)
{
	if (IsDead() || Desired == Stance)
	{
		return Desired == Stance;
	}
	if (Desired == ECedarStance::Prone)
	{
		return EnterProne();
	}
	if (Stance == ECedarStance::Prone)
	{
		return ExitProne(Desired);
	}
	if (Desired == ECedarStance::Crouching)
	{
		Crouch();
		return bIsCrouched;
	}
	UnCrouch();
	return !bIsCrouched;
}

void ACedarCharacter::UpdateCamera(float DeltaSeconds)
{
	const bool bAds = Weapons->IsAiming();
	const bool bScoped = IsSniperScoped();
	// True first person: the player sees their own arms holding the gun; only the head is hidden.
	// The whole body hides while sniper-scoped so nothing clips the scope view.
	if (GetMesh() && GetMesh()->bOwnerNoSee != bScoped)
	{
		GetMesh()->SetOwnerNoSee(bScoped);
	}
	SetHeadHidden(bFirstPerson);
	if (bFirstPerson)
	{
		UpdateFirstPersonEye(DeltaSeconds);
	}

	const float TargetBoomZ = (Stance == ECedarStance::Prone) ? ProneBoomZ
		: (bIsCrouched ? CrouchedBoomZ : StandingBoomZ);
	FVector BoomOffset = CameraBoom->SocketOffset;
	BoomOffset.Z = FMath::FInterpTo(BoomOffset.Z, TargetBoomZ, DeltaSeconds, CameraBlendSpeed);
	CameraBoom->SocketOffset = BoomOffset;

	const float TargetArm = bScoped ? 0.f : (bAds ? AdsArmLength : HipArmLength);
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
	bFirstPersonEyeValid = false;   // snap the eye to the head on the next update instead of gliding from the old spot
	SetHeadHidden(bEnable);
}

void ACedarCharacter::SetHeadHidden(bool bHidden)
{
	USkeletalMeshComponent* Body = GetMesh();
	if (Body == nullptr || bHeadHidden == bHidden || Body->GetBoneIndex(HeadBone) == INDEX_NONE)
	{
		return;
	}
	bHeadHidden = bHidden;
	if (bHidden)
	{
		Body->HideBoneByName(HeadBone, PBO_None);
	}
	else
	{
		Body->UnHideBoneByName(HeadBone);
	}
}

FVector ACedarCharacter::GetAnimatedHeadLocation() const
{
	// A hidden bone drops out of the animation's required bones and freezes at its reference pose, so rebuild the
	// head from its (animated) parent and the skeleton's reference parent -> head offset.
	const USkeletalMeshComponent* Body = GetMesh();
	const USkinnedAsset* Asset = Body ? Body->GetSkinnedAsset() : nullptr;
	if (Asset == nullptr)
	{
		return GetPawnViewLocation();
	}
	const FReferenceSkeleton& Ref = Asset->GetRefSkeleton();
	const int32 HeadIdx = Ref.FindBoneIndex(HeadBone);
	const int32 ParentIdx = HeadIdx != INDEX_NONE ? Ref.GetParentIndex(HeadIdx) : INDEX_NONE;
	if (ParentIdx == INDEX_NONE)
	{
		return Body->GetBoneLocation(HeadBone);
	}
	const FTransform Parent = Body->GetBoneTransform(Ref.GetBoneName(ParentIdx));
	return Parent.TransformPosition(Ref.GetRefBonePose()[HeadIdx].GetLocation());
}

void ACedarCharacter::UpdateFirstPersonEye(float DeltaSeconds)
{
	// Eyes sit in front of the (hidden) head bone, so the collapsed head skin and the suit collar stay behind the camera.
	const FVector YawFwd = FRotator(0.f, GetControlRotation().Yaw, 0.f).Vector();
	const FVector Target = GetAnimatedHeadLocation() + YawFwd * EyeForwardOfHeadCm + FVector(0.f, 0.f, EyeAboveHeadCm);
	FirstPersonEye = bFirstPersonEyeValid ? FMath::VInterpTo(FirstPersonEye, Target, DeltaSeconds, FirstPersonEyeFollowSpeed) : Target;
	bFirstPersonEyeValid = true;
	FirstPersonCamera->SetWorldLocation(FirstPersonEye);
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
void ACedarCharacter::TouchAim(bool bPressed) { Weapons->SetAiming(bPressed && !IsDead() && Weapons->GetCurrent() != ECedarWeapon::Knife); }
void ACedarCharacter::TouchCrouch()
{
	if (IsDead())
	{
		return;
	}
	if (Stance == ECedarStance::Prone)
	{
		SetStance(ECedarStance::Crouching);
		return;
	}
	bIsCrouched ? UnCrouch() : Crouch();
}

void ACedarCharacter::TouchProne()
{
	if (IsDead())
	{
		return;
	}
	if (Stance == ECedarStance::Prone)
	{
		if (!SetStance(ECedarStance::Standing))
		{
			SetStance(ECedarStance::Crouching);
		}
		return;
	}
	SetStance(ECedarStance::Prone);
}

void ACedarCharacter::TouchJump()
{
	if (IsDead())
	{
		return;
	}
	if (Stance == ECedarStance::Prone)
	{
		SetStance(ECedarStance::Standing);
		return;
	}
	if (bIsCrouched)
	{
		UnCrouch();
		return;
	}
	Jump();
}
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
	Input->BindKey(EKeys::Z, IE_Pressed, this, &ACedarCharacter::TouchProne);
	Input->BindKey(EKeys::R, IE_Pressed, this, &ACedarCharacter::TouchReload);
	Input->BindKey(EKeys::Q, IE_Pressed, this, &ACedarCharacter::TouchSwapWeapon);
	Input->BindKey(EKeys::E, IE_Pressed, this, &ACedarCharacter::TouchKnife);
	Input->BindKey(EKeys::V, IE_Pressed, this, &ACedarCharacter::TouchToggleView);
}
