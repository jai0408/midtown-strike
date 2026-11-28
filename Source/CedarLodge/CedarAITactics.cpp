// Tactical decisions for ACedarAIController (perception and aim live in CedarAIController.cpp).
#include "CedarAIController.h"

#include "CedarCharacter.h"
#include "CedarHealthComponent.h"
#include "CedarMapInfo.h"
#include "CedarTDMGameMode.h"
#include "CedarWeaponComponent.h"
#include "NavigationSystem.h"
#include "Navigation/PathFollowingComponent.h"

namespace
{
	constexpr float SuppressWindowS = 3.f;       // keep firing at the last known spot this long after losing sight
	constexpr float HuntAfterS = 6.f;            // then go and look
	constexpr float ForgetAfterS = 20.f;
	constexpr float CoverSearchRadiusCm = 1800.f;
	constexpr float CoverMinThreatDot = 0.35f;   // cover must face the threat (protected side toward it)
	constexpr float CoverMinThreatDistCm = 600.f;
	constexpr float FlankOffsetCm = 1600.f;
	constexpr float PeekMinS = 1.2f, PeekMaxS = 2.4f, DuckMinS = 0.8f, DuckMaxS = 1.6f;
	constexpr float CoverStayMaxS = 12.f;        // reposition eventually; static defenders get flanked
	constexpr float RetreatRecoverHealth = 85.f;
	constexpr float StuckSpeedCm = 40.f;
	constexpr float StuckTimeS = 3.f;
	constexpr float NavProjectExtentCm = 400.f;
	constexpr float AtCoverCm = 150.f;          // close enough to the cover point to count as behind it
}

void ACedarAIController::SetState(ECedarBotState NewState)
{
	const bool bKeepsCover = NewState == ECedarBotState::TakeCover || NewState == ECedarBotState::InCover
		|| NewState == ECedarBotState::Retreat;
	if (!bKeepsCover)
	{
		ReleaseCover();   // any state that is not using cover gives its spot back to the squad
	}
	State = NewState;
	StateStartTime = GetWorld()->GetTimeSeconds();
	bPeeking = false;
	if (ACedarCharacter* Me = GetSoldier(); Me && NewState != ECedarBotState::InCover && Me->bIsCrouched)
	{
		Me->UnCrouch();
	}
}

bool ACedarAIController::MoveToGoal(const FVector& Goal, float AcceptRadius)
{
	UNavigationSystemV1* Nav = FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld());
	FVector Dest = Goal;
	FNavLocation Projected;
	if (Nav && Nav->ProjectPointToNavigation(Goal, Projected, FVector(NavProjectExtentCm)))
	{
		Dest = Projected.Location;
	}
	MoveGoal = Dest;
	bMoving = true;
	if (MoveToLocation(Dest, AcceptRadius, true, true, true, true) == EPathFollowingRequestResult::Failed)
	{
		++FailedMoves;
		bMoving = false;
		return false;
	}
	return true;
}

void ACedarAIController::ReleaseCover()
{
	if (CoverIndex != INDEX_NONE)
	{
		if (ACedarTDMGameMode* Mode = GetMode())
		{
			Mode->ReleaseCover(CoverIndex, this);
		}
		CoverIndex = INDEX_NONE;
	}
}

void ACedarAIController::Think()
{
	CheckStuck();
	const ACedarCharacter* Me = GetSoldier();
	const FCedarDifficultySpec& Spec = CedarGame::GetDifficultySpec(Difficulty);
	const bool bThreat = HasTarget() && SinceSeen() < SuppressWindowS;
	if (bThreat && Me->GetHealth()->GetHealth() < Spec.RetreatHealth && State != ECedarBotState::Retreat)
	{
		if (TryTakeCover(true))
		{
			GetMode()->Callout(this, TEXT("falling back"));
			return;
		}
	}
	switch (State)
	{
	case ECedarBotState::Patrol: ThinkPatrol(); break;
	case ECedarBotState::Engage: ThinkEngage(); break;
	case ECedarBotState::TakeCover:
	case ECedarBotState::Flank: ThinkMoving(); break;
	case ECedarBotState::InCover: ThinkInCover(); break;
	case ECedarBotState::Suppress: ThinkSuppress(); break;
	case ECedarBotState::Hunt: ThinkHunt(); break;
	case ECedarBotState::Retreat: ThinkRetreat(); break;
	}
}

void ACedarAIController::ThinkPatrol()
{
	if (HasTarget() && SinceSeen() < 0.5f)
	{
		bFlankRolled = false;
		SetState(ECedarBotState::Engage);
		ThinkEngage();
		return;
	}
	if (bMoving && GetMoveStatus() == EPathFollowingStatus::Moving)
	{
		return;
	}
	// Head for the freshest team contact; otherwise sweep patrol points biased toward the enemy's side.
	FVector Goal;
	ACedarTDMGameMode* Mode = GetMode();
	if (!Mode->GetTeamContact(GetSoldier()->GetTeam(), Goal))
	{
		Goal = Mode->PickPatrolPoint(GetSoldier()->GetTeam());
	}
	MoveToGoal(Goal + FMath::VRand().GetSafeNormal2D() * FMath::FRandRange(200.f, 800.f), 200.f);
}

void ACedarAIController::ThinkEngage()
{
	if (!HasTarget() || SinceSeen() >= 0.6f)
	{
		SetState(ECedarBotState::Suppress);
		return;
	}
	const FCedarDifficultySpec& Spec = CedarGame::GetDifficultySpec(Difficulty);
	if (!bFlankRolled)
	{
		bFlankRolled = true;
		const float FlankChance = Role == ECedarSquadRole::Flanker ? Spec.FlankChance * 1.5f : Spec.FlankChance * 0.4f;
		if (Role != ECedarSquadRole::Overwatch && FMath::FRand() < FlankChance && TryFlank())
		{
			return;
		}
		if (FMath::FRand() < Spec.CoverChance && TryTakeCover(false))
		{
			return;
		}
	}
	// No cover taken: fight from here, sidestepping so the soldier is not a static target.
	if (!bMoving || GetMoveStatus() != EPathFollowingStatus::Moving)
	{
		const FVector Me = GetSoldier()->GetActorLocation();
		const FVector Side = FVector::CrossProduct((Target->GetActorLocation() - Me).GetSafeNormal2D(), FVector::UpVector);
		MoveToGoal(Me + Side * FMath::FRandRange(-350.f, 350.f), 80.f);
	}
}

bool ACedarAIController::TryTakeCover(bool bAwayFromThreat)
{
	ACedarTDMGameMode* Mode = GetMode();
	const ACedarMapInfo* Map = Mode->GetMapInfo();
	if (Map == nullptr)
	{
		return false;
	}
	const FVector Me = GetSoldier()->GetActorLocation();
	const FVector Threat = LastKnown;
	int32 Best = INDEX_NONE;
	float BestScore = TNumericLimits<float>::Max();
	for (int32 i = 0; i < Map->CoverPoints.Num(); ++i)
	{
		const FCedarCoverPoint& C = Map->CoverPoints[i];
		const float DistMe = FVector::Dist2D(C.Location, Me);
		const FVector ToThreat = (Threat - C.Location).GetSafeNormal2D();
		const float Facing = FVector::DotProduct(-C.Normal.GetSafeNormal2D(), ToThreat);
		const float DistThreat = FVector::Dist2D(C.Location, Threat);
		if (DistMe > CoverSearchRadiusCm || Facing < CoverMinThreatDot || DistThreat < CoverMinThreatDistCm
			|| !Mode->IsCoverFree(i, this))
		{
			continue;
		}
		// Prefer near cover; when retreating, prefer cover that also increases distance from the threat.
		const float Score = DistMe - (bAwayFromThreat ? DistThreat * 0.6f : 0.f) - Facing * 200.f;
		if (Score < BestScore)
		{
			BestScore = Score;
			Best = i;
		}
	}
	if (Best == INDEX_NONE)
	{
		return false;
	}
	if (!MoveToGoal(Map->CoverPoints[Best].Location, 60.f))
	{
		return false;   // unreachable cover is no cover: keep the current spot and fight from here
	}
	ReleaseCover();   // only now give up the old spot
	SetState(bAwayFromThreat ? ECedarBotState::Retreat : ECedarBotState::TakeCover);
	CoverIndex = Best;
	Mode->ReserveCover(Best, this);
	return true;
}

bool ACedarAIController::TryFlank()
{
	if (!HasTarget())
	{
		return false;
	}
	const FVector Me = GetSoldier()->GetActorLocation();
	const FVector T = Target->GetActorLocation();
	const FVector Dir = (T - Me).GetSafeNormal2D();
	const FVector Side = FVector::CrossProduct(Dir, FVector::UpVector) * (FMath::RandBool() ? 1.f : -1.f);
	// Come in from the side: a point beside the threat, not the straight line between us.
	const FVector Goal = T + Side * FlankOffsetCm - Dir * (FlankOffsetCm * 0.3f);
	UNavigationSystemV1* Nav = FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld());
	FNavLocation Projected;
	if (Nav == nullptr || !Nav->ProjectPointToNavigation(Goal, Projected, FVector(NavProjectExtentCm)))
	{
		return false;
	}
	SetState(ECedarBotState::Flank);
	MoveToGoal(Projected.Location, 150.f);
	GetMode()->Callout(this, TEXT("flanking"));
	return true;
}

void ACedarAIController::ThinkMoving()
{
	if (State == ECedarBotState::Flank && HasTarget() && SinceSeen() < 0.3f
		&& GetSoldier()->GetDistanceTo(Target.Get()) < FlankOffsetCm * 0.8f)
	{
		SetState(ECedarBotState::Engage);   // flanker made contact from the side
		return;
	}
	if (bMoving && GetMoveStatus() == EPathFollowingStatus::Moving)
	{
		return;
	}
	bMoving = false;
	if (State == ECedarBotState::TakeCover && CoverIndex != INDEX_NONE && IsAtCover())
	{
		SetState(ECedarBotState::InCover);
		NextPeekToggle = GetWorld()->GetTimeSeconds() + FMath::FRandRange(DuckMinS, DuckMaxS);
		return;
	}
	SetState(HasTarget() && SinceSeen() < 1.f ? ECedarBotState::Engage : ECedarBotState::Hunt);
}

void ACedarAIController::ThinkInCover()
{
	ACedarCharacter* Me = GetSoldier();
	const ACedarMapInfo* Map = GetMode()->GetMapInfo();
	if (Map == nullptr || !Map->CoverPoints.IsValidIndex(CoverIndex))
	{
		SetState(ECedarBotState::Engage);   // lost the cover spot: fight in the open
		return;
	}
	const double Now = GetWorld()->GetTimeSeconds();
	const bool bReloading = Me->GetWeapons()->IsReloading();
	if (Now >= NextPeekToggle || (bPeeking && bReloading))
	{
		// Peek to fire, then duck: duck through every reload and between bursts.
		bPeeking = !bPeeking && !bReloading;
		NextPeekToggle = Now + (bPeeking ? FMath::FRandRange(PeekMinS, PeekMaxS) : FMath::FRandRange(DuckMinS, DuckMaxS));
		const FCedarCoverPoint& C = Map->CoverPoints[CoverIndex];
		if (!C.bStanding)
		{
			bPeeking ? Me->UnCrouch() : Me->Crouch();
		}
		else
		{
			// Tall cover: step out sideways to peek, step back in to duck.
			const FVector Side = FVector::CrossProduct(C.Normal, FVector::UpVector).GetSafeNormal2D();
			MoveToGoal(bPeeking ? C.Location + Side * 90.f : C.Location, 30.f);
		}
	}
	const bool bLost = !HasTarget() || SinceSeen() > HuntAfterS;
	if (bLost || Now - StateStartTime > CoverStayMaxS)
	{
		SetState(bLost ? ECedarBotState::Hunt : ECedarBotState::Engage);
		bFlankRolled = false;
	}
}

void ACedarAIController::ThinkSuppress()
{
	if (HasTarget() && SinceSeen() < 0.3f)
	{
		SetState(ECedarBotState::Engage);
		return;
	}
	if (SinceSeen() > SuppressWindowS)
	{
		SetState(ECedarBotState::Hunt);
	}
}

void ACedarAIController::ThinkHunt()
{
	if (HasTarget() && SinceSeen() < 0.3f)
	{
		bFlankRolled = false;
		SetState(ECedarBotState::Engage);
		return;
	}
	if (SinceSeen() > ForgetAfterS)
	{
		Target.Reset();
		SetState(ECedarBotState::Patrol);
		return;
	}
	if (!bMoving || GetMoveStatus() != EPathFollowingStatus::Moving)
	{
		if (FVector::Dist2D(GetSoldier()->GetActorLocation(), LastKnown) < 400.f)
		{
			SetState(ECedarBotState::Patrol);   // nothing there: resume the sweep
			return;
		}
		MoveToGoal(LastKnown, 250.f);
	}
}

void ACedarAIController::ThinkRetreat()
{
	const ACedarCharacter* Me = GetSoldier();
	if (Me->GetHealth()->GetHealth() >= RetreatRecoverHealth)
	{
		bFlankRolled = false;
		SetState(HasTarget() && SinceSeen() < 2.f ? ECedarBotState::Engage : ECedarBotState::Hunt);
		return;
	}
	if (bMoving && GetMoveStatus() == EPathFollowingStatus::Moving)
	{
		return;
	}
	bMoving = false;
	if (CoverIndex != INDEX_NONE && !Me->bIsCrouched && IsAtCover())
	{
		GetSoldier()->Crouch();   // at cover: stay low until health regenerates
	}
}

bool ACedarAIController::IsAtCover() const
{
	const ACedarMapInfo* Map = GetMode() ? GetMode()->GetMapInfo() : nullptr;
	return Map && Map->CoverPoints.IsValidIndex(CoverIndex)
		&& FVector::Dist2D(GetSoldier()->GetActorLocation(), Map->CoverPoints[CoverIndex].Location) < AtCoverCm;
}

void ACedarAIController::CheckStuck()
{
	const ACedarCharacter* Me = GetSoldier();
	const double Now = GetWorld()->GetTimeSeconds();
	const bool bShouldMove = bMoving && GetMoveStatus() == EPathFollowingStatus::Moving;
	if (!bShouldMove || FVector::Dist2D(Me->GetActorLocation(), LastProgressPos) > StuckSpeedCm)
	{
		LastProgressPos = Me->GetActorLocation();
		LastProgressTime = Now;
		return;
	}
	if (Now - LastProgressTime > StuckTimeS)
	{
		++StuckCount;
		StopMovement();
		bMoving = false;
		ReleaseCover();
		SetState(ECedarBotState::Patrol);
		LastProgressTime = Now;
	}
}
