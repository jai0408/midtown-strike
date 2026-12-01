#include "CedarAIController.h"

#include "CedarCharacter.h"
#include "CedarHealthComponent.h"
#include "CedarTDMGameMode.h"
#include "CedarWeaponComponent.h"
#include "Engine/World.h"

namespace
{
	constexpr float PerceiveIntervalS = 0.2f;    // sight checks; aim and trigger still update every frame
	constexpr float CloseAwarenessCm = 250.f;    // a soldier always notices someone this close, any direction
	constexpr float AimTurnRateDeg = 540.f;      // max turn speed while tracking (deg/s)
	constexpr float AimJitterIntervalS = 0.35f;
	constexpr float SettledErrorFraction = 0.33f;
	constexpr float ReferenceRangeCm = 3000.f;   // aim error is specified at 30 m and grows a little with range
	constexpr float FireConeDeg = 6.f;           // only pull the trigger when roughly on target
	constexpr float ChestHeightCm = 30.f;        // above the capsule centre (standing)
	constexpr float HeadHeightCm = 70.f;
	constexpr float CrouchedChestCm = 20.f;
	constexpr float CrouchedHeadCm = 48.f;
	constexpr float ProneChestCm = 8.f;
	constexpr float ProneHeadCm = 18.f;
	constexpr float SniperMinRangeCm = 2500.f;
	constexpr float KnifeRangeCm = 220.f;
	constexpr float HearingMemoryS = 1.f;
	constexpr float SidearmRangeCm = 1500.f;

	float TargetChestOffsetZ(const ACedarCharacter* Target)
	{
		if (Target && Target->IsProne()) { return ProneChestCm; }
		if (Target && Target->bIsCrouched) { return CrouchedChestCm; }
		return ChestHeightCm;
	}

	float TargetHeadOffsetZ(const ACedarCharacter* Target)
	{
		if (Target && Target->IsProne()) { return ProneHeadCm; }
		if (Target && Target->bIsCrouched) { return CrouchedHeadCm; }
		return HeadHeightCm;
	}
}

ACedarAIController::ACedarAIController()
{
	PrimaryActorTick.bCanEverTick = true;
	bSetControlRotationFromPawnOrientation = false;   // UpdateAim owns the view so aim error and turn speed apply
	bWantsPlayerState = true;
}

void ACedarAIController::Configure(ECedarDifficulty InDifficulty, ECedarSquadRole InRole)
{
	Difficulty = InDifficulty;
	Role = InRole;
}

ACedarCharacter* ACedarAIController::GetSoldier() const { return Cast<ACedarCharacter>(GetPawn()); }
ACedarTDMGameMode* ACedarAIController::GetMode() const { return GetWorld()->GetAuthGameMode<ACedarTDMGameMode>(); }

void ACedarAIController::OnPossess(APawn* InPawn)
{
	Super::OnPossess(InPawn);
	Target.Reset();
	SetState(ECedarBotState::Patrol);
	SmoothedAim = InPawn ? InPawn->GetActorRotation() : FRotator::ZeroRotator;
	SetControlRotation(SmoothedAim);
	// Stagger thinking so ten bots never all run their decision logic on the same frame.
	NextThinkTime = GetWorld()->GetTimeSeconds() + FMath::FRandRange(0.f, 0.3f);
	LastProgressPos = InPawn ? InPawn->GetActorLocation() : FVector::ZeroVector;
	LastProgressTime = GetWorld()->GetTimeSeconds();
	bFlankRolled = false;
	BurstStartShots = 0;     // the new pawn's weapon starts counting shots from zero
	BurstPauseUntil = 0.0;
	ChooseWeapon();
}

void ACedarAIController::OnUnPossess()
{
	ReleaseCover();
	Super::OnUnPossess();
}

void ACedarAIController::NotifyDamaged(ACedarCharacter* Attacker)
{
	if (Attacker == nullptr)
	{
		return;
	}
	// Being shot reveals roughly where it came from, even from behind.
	LastKnown = Attacker->GetActorLocation();
	if (!HasTarget())
	{
		Target = Attacker;
		FirstSeenTime = GetWorld()->GetTimeSeconds();
		LastSeenTime = FirstSeenTime;
	}
	NextThinkTime = 0.0;   // react on the next tick
}

bool ACedarAIController::HasTarget() const
{
	return Target.IsValid() && !Target->IsDead();
}

float ACedarAIController::SinceSeen() const
{
	return static_cast<float>(GetWorld()->GetTimeSeconds() - LastSeenTime);
}

bool ACedarAIController::CanSee(const ACedarCharacter* Other) const
{
	const ACedarCharacter* Me = GetSoldier();
	const FCedarDifficultySpec& Spec = CedarGame::GetDifficultySpec(Difficulty);
	const FVector Eyes = Me->GetPawnViewLocation();
	const FVector Chest = Other->GetActorLocation() + FVector(0.f, 0.f, TargetChestOffsetZ(Other));
	const FVector To = Chest - Eyes;
	const float Dist = To.Size();
	if (Dist > Spec.SightRangeCm)
	{
		return false;
	}
	const FVector Facing = GetControlRotation().Vector();
	const float CosHalf = FMath::Cos(FMath::DegreesToRadians(Spec.SightHalfAngleDeg));
	if (Dist > CloseAwarenessCm && FVector::DotProduct(Facing, To / Dist) < CosHalf)
	{
		return false;
	}
	FCollisionQueryParams Params(SCENE_QUERY_STAT(CedarSight), false, Me);
	Params.AddIgnoredActor(Other);
	FHitResult Hit;
	// World geometry blocks sight; soldiers do not (capsules ignore Visibility), so allies never hide enemies.
	return !GetWorld()->LineTraceSingleByChannel(Hit, Eyes, Chest, ECC_Visibility, Params)
		|| Hit.GetActor() == Other;
}

void ACedarAIController::Perceive()
{
	ACedarTDMGameMode* Mode = GetMode();
	const ACedarCharacter* Me = GetSoldier();
	ACedarCharacter* Best = nullptr;
	float BestDistSq = TNumericLimits<float>::Max();
	for (ACedarCharacter* Other : Mode->GetSoldiers())
	{
		if (Other && Other != Me && !Other->IsDead() && Other->GetTeam() != Me->GetTeam() && CanSee(Other))
		{
			const float DistSq = FVector::DistSquared(Other->GetActorLocation(), Me->GetActorLocation());
			// Keep the current target unless someone is much closer: switching targets every tick looks robotic.
			const float Bias = (Other == Target.Get()) ? 0.5f : 1.f;
			if (DistSq * Bias < BestDistSq)
			{
				BestDistSq = DistSq * Bias;
				Best = Other;
			}
		}
	}
	const double Now = GetWorld()->GetTimeSeconds();
	if (Best == nullptr)
	{
		Hear();
		return;
	}
	if (Best != Target.Get() || SinceSeen() > 2.f)
	{
		FirstSeenTime = Now;   // a newly spotted enemy starts the reaction-time clock
		TrackStartTime = Now;
	}
	Target = Best;
	LastSeenTime = Now;
	LastKnown = Best->GetActorLocation();
	Mode->ShareContact(Me->GetTeam(), LastKnown, this);
}

void ACedarAIController::Hear()
{
	const FCedarDifficultySpec& Spec = CedarGame::GetDifficultySpec(Difficulty);
	const ACedarCharacter* Me = GetSoldier();
	const double Now = GetWorld()->GetTimeSeconds();
	for (const FCedarNoise& Noise : GetMode()->GetNoises())
	{
		if (Noise.Team != Me->GetTeam() && Now - Noise.Time < HearingMemoryS
			&& FVector::Dist(Noise.Location, Me->GetActorLocation()) < Spec.HearingRangeCm)
		{
			LastKnown = Noise.Location;   // investigate gunfire; does not count as seeing the shooter
			if (State == ECedarBotState::Patrol)
			{
				MoveToGoal(LastKnown, 300.f);
			}
			return;
		}
	}
}

FVector ACedarAIController::ComputeAimPoint() const
{
	const ACedarCharacter* T = Target.Get();
	const bool bVisible = T && SinceSeen() < PerceiveIntervalS * 2.f;
	if (!bVisible)
	{
		return LastKnown + FVector(0.f, 0.f, ChestHeightCm);
	}
	// Roll headshot bias per aim-jitter window so a single engagement never locks onto the head permanently.
	const float HeadBias = CedarGame::GetDifficultySpec(Difficulty).HeadshotBias;
	const bool bHead = FMath::Frac(static_cast<float>(NextAimJitterTime) * 7.31f) < HeadBias;
	return T->GetActorLocation() + FVector(0.f, 0.f, bHead ? TargetHeadOffsetZ(T) : TargetChestOffsetZ(T));
}

void ACedarAIController::UpdateAim(float DeltaSeconds)
{
	const ACedarCharacter* Me = GetSoldier();
	const double Now = GetWorld()->GetTimeSeconds();
	FRotator Desired;
	if (HasTarget() || State == ECedarBotState::Suppress)
	{
		Desired = (ComputeAimPoint() - Me->GetPawnViewLocation()).Rotation();
		const FCedarDifficultySpec& Spec = CedarGame::GetDifficultySpec(Difficulty);
		if (Now >= NextAimJitterTime)
		{
			const float Settle = FMath::Clamp(static_cast<float>(Now - TrackStartTime) / Spec.AimSettleS, 0.f, 1.f);
			const float RangeScale = FMath::Lerp(0.8f, 1.3f, FMath::Clamp(Me->GetDistanceTo(Target.Get()) / ReferenceRangeCm, 0.f, 2.f) * 0.5f);
			const float ErrDeg = Spec.AimErrorDeg * FMath::Lerp(1.f, SettledErrorFraction, Settle) * RangeScale;
			AimJitter = FRotator(FMath::FRandRange(-ErrDeg, ErrDeg) * 0.6f, FMath::FRandRange(-ErrDeg, ErrDeg), 0.f);
			NextAimJitterTime = Now + AimJitterIntervalS;
		}
		Desired += AimJitter;
	}
	else
	{
		const FVector Vel = Me->GetVelocity();
		Desired = Vel.SizeSquared2D() > 100.f ? FRotator(0.f, Vel.Rotation().Yaw, 0.f) : SmoothedAim;
	}
	SmoothedAim = FMath::RInterpConstantTo(SmoothedAim, Desired, DeltaSeconds, AimTurnRateDeg);
	SetControlRotation(SmoothedAim);
}

void ACedarAIController::UpdateControlRotation(float DeltaTime, bool bUpdatePawn)
{
	// UpdateAim sets the control rotation; only push it to the pawn here (no focus-driven snapping).
	if (APawn* P = GetPawn(); P && bUpdatePawn)
	{
		P->FaceRotation(GetControlRotation(), DeltaTime);
	}
}

void ACedarAIController::ChooseWeapon()
{
	ACedarCharacter* Me = GetSoldier();
	if (Me == nullptr)
	{
		return;
	}
	UCedarWeaponComponent* W = Me->GetWeapons();
	const bool bFighting = HasTarget() && SinceSeen() < 2.f;
	const float Dist = HasTarget() ? Me->GetDistanceTo(Target.Get()) : 5000.f;
	if (bFighting && Dist < KnifeRangeCm)
	{
		W->Equip(ECedarWeapon::Knife);
		return;
	}
	const auto IsDry = [W](ECedarWeapon Weapon) { const FCedarWeaponState& A = W->GetStateOf(Weapon); return A.Magazine == 0 && A.Reserve == 0; };
	// Overwatch carries the sniper for long angles; an empty sniper falls back to the rifle, not the sidearm.
	const bool bWantSniper = Role == ECedarSquadRole::Overwatch && Dist > SniperMinRangeCm && !IsDry(ECedarWeapon::Sniper);
	const ECedarWeapon Primary = bWantSniper ? ECedarWeapon::Sniper : ECedarWeapon::Rifle;
	const FCedarWeaponState& PrimaryAmmo = W->GetStateOf(Primary);
	const FCedarWeaponState& PistolAmmo = W->GetStateOf(ECedarWeapon::Pistol);
	const bool bPrimaryDry = IsDry(Primary);
	// Close fight with an empty primary magazine: draw the sidearm if it has rounds in it (a reload under fire is
	// slower) and stay on it while it does; then go back to the primary, which reloads once equipped.
	const bool bCloseFight = bFighting && Dist < SidearmRangeCm;
	const bool bSidearm = PistolAmmo.Magazine > 0 && (bPrimaryDry || (bCloseFight && PrimaryAmmo.Magazine == 0));
	if (!bSidearm && bPrimaryDry && IsDry(ECedarWeapon::Pistol))
	{
		W->Equip(ECedarWeapon::Knife);   // nothing left to shoot
		return;
	}
	W->Equip(bSidearm ? ECedarWeapon::Pistol : Primary);
}

void ACedarAIController::UpdateTrigger()
{
	ACedarCharacter* Me = GetSoldier();
	UCedarWeaponComponent* W = Me->GetWeapons();
	const FCedarDifficultySpec& Spec = CedarGame::GetDifficultySpec(Difficulty);
	const double Now = GetWorld()->GetTimeSeconds();
	const bool bVisible = HasTarget() && SinceSeen() < PerceiveIntervalS * 2.f;
	const bool bReacted = Now - FirstSeenTime >= Spec.ReactionS;
	const bool bSuppressing = State == ECedarBotState::Suppress && Spec.bSuppress;
	const bool bDucked = State == ECedarBotState::InCover && !bPeeking;
	bool bFire = ((bVisible && bReacted) || bSuppressing) && !bDucked && Now >= BurstPauseUntil;
	if (bFire)
	{
		// Compare against the aim point with the bot's own wobble allowed: an inaccurate shot still gets fired.
		const FVector AimDir = GetControlRotation().Vector();
		const FVector ToAim = (ComputeAimPoint() - Me->GetPawnViewLocation()).GetSafeNormal();
		const float ConeDeg = FireConeDeg + FMath::Abs(AimJitter.Yaw) + FMath::Abs(AimJitter.Pitch);
		bFire = FVector::DotProduct(AimDir, ToAim) > FMath::Cos(FMath::DegreesToRadians(ConeDeg));
	}
	// Disciplined bursts: after BurstRounds shots, pause before the next burst.
	if (W->GetShotsFired() - BurstStartShots >= Spec.BurstRounds)
	{
		BurstPauseUntil = Now + Spec.BurstPauseS * FMath::FRandRange(0.8f, 1.2f);
		BurstStartShots = W->GetShotsFired();
		bFire = false;
	}
	if (!bVisible && !bSuppressing)
	{
		BurstStartShots = W->GetShotsFired();   // a new contact starts a fresh burst
	}
	W->SetAiming(bVisible && W->GetCurrent() == ECedarWeapon::Sniper);
	// Semi-automatic weapons need the trigger released between shots: pulse it.
	const bool bSemi = !W->GetSpec().bAutomatic;
	W->SetTriggerHeld(bFire && !(bSemi && W->IsTriggerConsumed()));
	if (!bVisible && W->GetState().Magazine < W->GetSpec().MagazineSize / 2)
	{
		W->StartReload();   // top up between fights
	}
}

void ACedarAIController::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	ACedarCharacter* Me = GetSoldier();
	ACedarTDMGameMode* Mode = GetMode();
	if (Me == nullptr || Me->IsDead() || Mode == nullptr || Mode->IsMatchOver())
	{
		if (Me)
		{
			Me->GetWeapons()->SetTriggerHeld(false);
		}
		ReleaseCover();   // the dead do not hold cover for the whole respawn delay
		return;
	}
	const double Now = GetWorld()->GetTimeSeconds();
	if (Now >= NextPerceiveTime)
	{
		Perceive();
		NextPerceiveTime = Now + PerceiveIntervalS;
	}
	if (Now >= NextThinkTime)
	{
		Think();
		ChooseWeapon();
		NextThinkTime = Now + FMath::FRandRange(0.2f, 0.3f);
	}
	DistanceWalkedCm += Me->GetVelocity().Size2D() * DeltaSeconds;
	UpdateAim(DeltaSeconds);
	UpdateTrigger();
}
