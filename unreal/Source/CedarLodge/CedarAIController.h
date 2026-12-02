#pragma once

#include "CoreMinimal.h"
#include "AIController.h"
#include "CedarTypes.h"
#include "CedarAIController.generated.h"

class ACedarCharacter;
class ACedarTDMGameMode;

/** What the soldier is doing right now. */
UENUM()
enum class ECedarBotState : uint8
{
	Patrol,     // moving toward likely contact (team intel, enemy side)
	Engage,     // enemy in sight: fight from where it stands or move to cover
	TakeCover,  // moving into a cover point that protects from the threat
	InCover,    // using cover: duck during pauses and reloads, peek to fire
	Flank,      // swinging wide around the threat's side
	Suppress,   // lost sight briefly: fire at the last known position
	Hunt,       // lost sight for a while: move to the last known position
	Retreat     // badly hurt: break contact to regenerate
};

/** Squad roles, assigned once per life by slot index (like a fire team). */
UENUM()
enum class ECedarSquadRole : uint8
{
	Assault,
	Flanker,
	Overwatch,   // carries the sniper and holds long angles
	Support
};

/**
 * Hand-built tactical soldier AI (planned with Antigravity): sight/hearing perception, reaction time, aim that
 * settles while tracking, disciplined bursts, cover with peeking, flanking, suppression, retreat to regenerate,
 * and squad intel sharing with zone callouts. All numbers come from FCedarDifficultySpec.
 */
UCLASS()
class CEDARLODGE_API ACedarAIController : public AAIController
{
	GENERATED_BODY()

public:
	ACedarAIController();

	void Configure(ECedarDifficulty InDifficulty, ECedarSquadRole InRole);
	void NotifyDamaged(ACedarCharacter* Attacker);
	ECedarBotState GetBotState() const { return State; }
	ECedarSquadRole GetRole() const { return Role; }
	int32 GetStuckCount() const { return StuckCount; }
	int32 GetFailedMoves() const { return FailedMoves; }
	float GetDistanceWalkedCm() const { return DistanceWalkedCm; }

protected:
	virtual void OnPossess(APawn* InPawn) override;
	virtual void OnUnPossess() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void UpdateControlRotation(float DeltaTime, bool bUpdatePawn = true) override;

private:
	// Perception and aim (CedarAIController.cpp)
	ACedarCharacter* GetSoldier() const;
	ACedarTDMGameMode* GetMode() const;
	void Perceive();
	bool CanSee(const ACedarCharacter* Other) const;
	void Hear();
	void UpdateAim(float DeltaSeconds);
	void UpdateTrigger();
	FVector ComputeAimPoint() const;
	void ChooseWeapon();

	// Tactics (CedarAITactics.cpp)
	void Think();
	void ThinkPatrol();
	void ThinkEngage();
	void ThinkInCover();
	void ThinkSuppress();
	void ThinkRetreat();
	void ThinkHunt();
	void ThinkMoving();
	bool TryTakeCover(bool bAwayFromThreat);
	bool TryFlank();
	void SetState(ECedarBotState NewState);
	bool MoveToGoal(const FVector& Goal, float AcceptRadius);   // false when the path finder refuses
	void ReleaseCover();
	bool IsAtCover() const;
	void CheckStuck();
	float SinceSeen() const;
	bool HasTarget() const;

	ECedarDifficulty Difficulty = ECedarDifficulty::Normal;
	ECedarSquadRole Role = ECedarSquadRole::Assault;
	ECedarBotState State = ECedarBotState::Patrol;

	TWeakObjectPtr<ACedarCharacter> Target;
	FVector LastKnown = FVector::ZeroVector;
	double LastSeenTime = -100.0;
	double FirstSeenTime = -100.0;     // when the current target came into view (reaction delay)
	double TrackStartTime = -100.0;    // continuous tracking start (aim settles over time)
	double StateStartTime = 0.0;
	double NextThinkTime = 0.0;
	double NextPerceiveTime = 0.0;
	double NextAimJitterTime = 0.0;
	double BurstPauseUntil = 0.0;
	int32 BurstStartShots = 0;
	FRotator AimJitter = FRotator::ZeroRotator;
	FRotator SmoothedAim = FRotator::ZeroRotator;

	int32 CoverIndex = INDEX_NONE;
	bool bPeeking = false;
	double NextPeekToggle = 0.0;
	FVector MoveGoal = FVector::ZeroVector;
	bool bMoving = false;
	FVector LastProgressPos = FVector::ZeroVector;
	double LastProgressTime = 0.0;
	int32 StuckCount = 0;
	int32 FailedMoves = 0;          // move requests the path finder refused (no navmesh, unreachable goal)
	float DistanceWalkedCm = 0.f;   // autotest metric: proves bots actually travel
	bool bFlankRolled = false;
};
