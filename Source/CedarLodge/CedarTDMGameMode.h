#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "CedarTypes.h"
#include "CedarTDMGameMode.generated.h"

class ACedarAIController;
class ACedarCharacter;
class ACedarMapInfo;

/** A gunshot other soldiers can hear. */
struct FCedarNoise
{
	FVector Location = FVector::ZeroVector;
	double Time = 0.0;
	ECedarTeam Team = ECedarTeam::None;
};

/** One soldier's seat in the match (keeps stats across respawns). */
struct FCedarSlot
{
	TWeakObjectPtr<AController> Controller;
	TWeakObjectPtr<ACedarCharacter> Pawn;
	ECedarTeam Team = ECedarTeam::None;
	FString Name;
	int32 Kills = 0;
	int32 Deaths = 0;
	int32 Headshots = 0;
};

struct FCedarFeedLine
{
	FString Text;
	double Time = 0.0;
};

/**
 * Offline 5v5 Team Deathmatch: the player plus 4 bots (Alpha) against 5 bots (Bravo). First to 50 kills or the
 * leader after 10 minutes wins; soldiers respawn after a short delay at the safest team spawn.
 * Options (URL or command line): ?Difficulty=Easy|Normal|Hard|VeryHard, -CedarAutoTest=<seconds> runs the match with
 * bots only (the camera follows an Alpha bot), logs CEDAR_TEST results and quits.
 */
UCLASS()
class CEDARLODGE_API ACedarTDMGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	ACedarTDMGameMode();

	virtual void StartPlay() override;

	/** Clears any current match and starts a fresh 5v5 at the given difficulty (menu PLAY / PLAY AGAIN). */
	void BeginMatch(ECedarDifficulty InDifficulty);
	/** Removes every soldier and bot and stops the match (back to the main menu). */
	void ClearMatch();
	bool HasMatchStarted() const { return bMatchStarted; }
	virtual void Tick(float DeltaSeconds) override;

	// Reported by soldiers and weapons
	void ReportGunshot(ACedarCharacter* Shooter);
	void ReportDamage(ACedarCharacter* Victim, ACedarCharacter* Attacker);
	void ReportKill(ACedarCharacter* Victim, AController* Killer, bool bHeadshot);

	// Queried by bots
	const TArray<ACedarCharacter*>& GetSoldiers() const { return Soldiers; }
	const TArray<FCedarNoise>& GetNoises() const { return Noises; }
	const ACedarMapInfo* GetMapInfo() const { return MapInfo; }
	void ShareContact(ECedarTeam Team, const FVector& Location, ACedarAIController* Reporter);
	bool GetTeamContact(ECedarTeam Team, FVector& OutLocation) const;
	FVector PickPatrolPoint(ECedarTeam Team) const;
	bool IsCoverFree(int32 Index, const AController* Asker) const;
	void ReserveCover(int32 Index, AController* Owner);
	void ReleaseCover(int32 Index, AController* Owner);
	void Callout(ACedarAIController* Bot, const TCHAR* What);

	// Read by the HUD
	int32 GetScore(ECedarTeam Team) const { return Scores[static_cast<int32>(Team)]; }
	float GetTimeLeft() const;
	bool IsMatchOver() const { return bMatchOver; }
	ECedarTeam GetWinner() const { return Winner; }
	ECedarDifficulty GetDifficulty() const { return Difficulty; }
	const TArray<FCedarSlot>& GetSlots() const { return Slots; }
	const TArray<FCedarFeedLine>& GetFeed() const { return Feed; }
	const FString& GetLastPlayerKilledBy() const { return LastPlayerKilledBy; }
	double GetPlayerDeathTime() const { return PlayerDeathTime; }
	bool WasPlayerKilledByHeadshot() const { return bPlayerKilledByHeadshot; }
	const FString& GetLastPlayerVictim() const { return LastPlayerVictim; }
	double GetPlayerKillTime() const { return PlayerKillTime; }
	bool WasPlayerKillHeadshot() const { return bPlayerKillHeadshot; }

private:
	void ReadOptions();
	void CreateSlots();
	void SpawnSlot(int32 SlotIndex);
	FVector ChooseSpawn(ECedarTeam Team);
	void AddFeed(const FString& Line);
	void EndMatch(ECedarTeam InWinner);
	void TickAutoTest();
	void LogAutoTestSummary() const;
	int32 FindSlot(const AController* C) const;

	UPROPERTY()
	TObjectPtr<ACedarMapInfo> MapInfo;
	TArray<ACedarCharacter*> Soldiers;   // alive and dead bodies still in the world; rebuilt on spawn/destroy
	TArray<FCedarSlot> Slots;
	TArray<FCedarNoise> Noises;
	TArray<FCedarFeedLine> Feed;
	TMap<int32, TWeakObjectPtr<AController>> CoverOwners;
	TMap<FVector, double> SpawnUsedTime;
	FVector TeamContact[2];
	double TeamContactTime[2] = { -100.0, -100.0 };
	int32 Scores[3] = { 0, 0, 0 };
	double MatchStartTime = 0.0;
	bool bMatchOver = false;
	bool bMatchStarted = false;
	bool bQuickStart = false;
	ECedarTeam Winner = ECedarTeam::None;
	ECedarDifficulty Difficulty = ECedarDifficulty::Normal;
	FString LastPlayerKilledBy;
	double PlayerDeathTime = -100.0;
	bool bPlayerKilledByHeadshot = false;
	FString LastPlayerVictim;
	double PlayerKillTime = -100.0;
	bool bPlayerKillHeadshot = false;
	float AutoTestSeconds = 0.f;
	double NextAutoTestLog = 0.0;
};
