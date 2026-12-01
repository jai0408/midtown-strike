#include "CedarTDMGameMode.h"

#include "CedarAIController.h"
#include "CedarAudioSubsystem.h"
#include "CedarCharacter.h"
#include "CedarHUD.h"
#include "CedarHealthComponent.h"
#include "CedarMapInfo.h"
#include "CedarPlayerController.h"
#include "CedarWeaponComponent.h"
#include "EngineUtils.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "TimerManager.h"

DEFINE_LOG_CATEGORY_STATIC(LogCedarMatch, Log, All);

namespace
{
	constexpr float NoiseMemoryS = 1.5f;
	constexpr float NoEnemyDistanceCm = 100000.f;
	constexpr double SpawnReuseS = 4.0;
	constexpr float SpawnReusePenaltyCm = 1500.f;   // tie-breaker only: enemy distance must still dominate
	constexpr float ContactMemoryS = 12.f;
	constexpr float CorpseLifeS = 8.f;
	constexpr float SpawnHeightCm = 110.f;
	constexpr float FeedLifeS = 6.f;
	constexpr int32 FeedMax = 5;
	constexpr float AutoTestLogIntervalS = 15.f;
	const TCHAR* AlphaNames[] = { TEXT("You"), TEXT("Hawk"), TEXT("Rook"), TEXT("Vega"), TEXT("Mako") };
	const TCHAR* BravoNames[] = { TEXT("Wolf"), TEXT("Ash"), TEXT("Kilo"), TEXT("Rex"), TEXT("Nyx") };
	// Fire-team roles by slot: two riflemen, a flanker, a marksman on overwatch, and a support gunner.
	const ECedarSquadRole SlotRoles[] = { ECedarSquadRole::Assault, ECedarSquadRole::Flanker, ECedarSquadRole::Overwatch,
		ECedarSquadRole::Support, ECedarSquadRole::Assault };

	int32 TeamIndex(ECedarTeam Team) { return static_cast<int32>(Team); }
	ECedarTeam Enemy(ECedarTeam Team) { return Team == ECedarTeam::Alpha ? ECedarTeam::Bravo : ECedarTeam::Alpha; }
}

ACedarTDMGameMode::ACedarTDMGameMode()
{
	PrimaryActorTick.bCanEverTick = true;
	DefaultPawnClass = nullptr;   // soldiers are spawned by the mode, not by the engine's default player start flow
	PlayerControllerClass = ACedarPlayerController::StaticClass();
	HUDClass = ACedarHUD::StaticClass();
}

void ACedarTDMGameMode::ReadOptions()
{
	FString DifficultyText = UGameplayStatics::ParseOption(OptionsString, TEXT("Difficulty"));
	FParse::Value(FCommandLine::Get(), TEXT("CedarDifficulty="), DifficultyText);
	const TCHAR* Names[] = { TEXT("Easy"), TEXT("Normal"), TEXT("Hard"), TEXT("VeryHard") };
	for (int32 i = 0; i < UE_ARRAY_COUNT(Names); ++i)
	{
		if (DifficultyText.Equals(Names[i], ESearchCase::IgnoreCase))
		{
			Difficulty = static_cast<ECedarDifficulty>(i);
		}
	}
	FParse::Value(FCommandLine::Get(), TEXT("CedarAutoTest="), AutoTestSeconds);
	bQuickStart = FParse::Param(FCommandLine::Get(), TEXT("CedarQuickStart"));
}

void ACedarTDMGameMode::StartPlay()
{
	Super::StartPlay();
	ReadOptions();
	TActorIterator<ACedarMapInfo> FirstInfo(GetWorld());   // the build places exactly one
	MapInfo = FirstInfo ? *FirstInfo : nullptr;
	if (MapInfo == nullptr || MapInfo->AlphaSpawns.Num() == 0 || MapInfo->BravoSpawns.Num() == 0)
	{
		UE_LOG(LogCedarMatch, Error, TEXT("CEDAR_MATCH no ACedarMapInfo with spawns in the level; rebuild the map"));
		return;
	}
	// Normally the main menu starts the match; tests start straight away.
	if (AutoTestSeconds > 0.f || bQuickStart)
	{
		BeginMatch(Difficulty);
	}
}

void ACedarTDMGameMode::BeginMatch(ECedarDifficulty InDifficulty)
{
	if (MapInfo == nullptr)
	{
		return;
	}
	ClearMatch();
	Difficulty = InDifficulty;
	MatchStartTime = GetWorld()->GetTimeSeconds();
	NextAutoTestLog = 0.0;
	bMatchStarted = true;
	CreateSlots();
	for (int32 i = 0; i < Slots.Num(); ++i)
	{
		SpawnSlot(i);
	}
	UE_LOG(LogCedarMatch, Warning, TEXT("CEDAR_MATCH started difficulty=%d autotest=%.0f cover=%d patrol=%d"),
		static_cast<int32>(Difficulty), AutoTestSeconds, MapInfo->CoverPoints.Num(), MapInfo->PatrolPoints.Num());
}

void ACedarTDMGameMode::ClearMatch()
{
	GetWorldTimerManager().ClearAllTimersForObject(this);   // pending respawns belong to the old match
	for (FCedarSlot& Slot : Slots)
	{
		if (AController* C = Slot.Controller.Get())
		{
			C->UnPossess();
			if (Cast<APlayerController>(C) == nullptr)
			{
				C->Destroy();
			}
		}
	}
	for (TActorIterator<ACedarCharacter> It(GetWorld()); It; ++It)
	{
		It->Destroy();   // living soldiers and corpses
	}
	Slots.Reset();
	Soldiers.Reset();
	Noises.Reset();
	Feed.Reset();
	CoverOwners.Reset();
	SpawnUsedTime.Reset();
	TeamContactTime[0] = TeamContactTime[1] = -100.0;
	Scores[0] = Scores[1] = Scores[2] = 0;
	bMatchOver = false;
	bMatchStarted = false;
	Winner = ECedarTeam::None;
	LastPlayerKilledBy.Reset();
	PlayerDeathTime = -100.0;
	bPlayerKilledByHeadshot = false;
	LastPlayerVictim.Reset();
	PlayerKillTime = -100.0;
	bPlayerKillHeadshot = false;
}

void ACedarTDMGameMode::CreateSlots()
{
	APlayerController* Player = UGameplayStatics::GetPlayerController(this, 0);
	const bool bGripCamOnly = FParse::Param(FCommandLine::Get(), TEXT("CedarGripCam"));
	for (int32 TeamIdx = 0; TeamIdx < 2; ++TeamIdx)
	{
		for (int32 i = 0; i < CedarGame::TeamSize; ++i)
		{
			if (bGripCamOnly && (TeamIdx != 0 || i != 0))
			{
				continue;   // grip inspection spawns only the player pawn so bots cannot interrupt or kill it
			}
			FCedarSlot Slot;
			Slot.Team = static_cast<ECedarTeam>(TeamIdx);
			Slot.Name = TeamIdx == 0 ? AlphaNames[i] : BravoNames[i];
			const bool bHuman = TeamIdx == 0 && i == 0 && AutoTestSeconds <= 0.f && Player != nullptr;
			if (bHuman)
			{
				Slot.Controller = Player;
			}
			else
			{
				ACedarAIController* Bot = GetWorld()->SpawnActor<ACedarAIController>();
				Bot->Configure(Difficulty, SlotRoles[i]);
				Slot.Controller = Bot;
				if (TeamIdx == 0 && i == 0)
				{
					Slot.Name = TEXT("Lead");   // autotest: a bot takes the player's seat
				}
			}
			Slots.Add(Slot);
		}
	}
}

FVector ACedarTDMGameMode::ChooseSpawn(ECedarTeam Team)
{
	const TArray<FVector>& Points = Team == ECedarTeam::Alpha ? MapInfo->AlphaSpawns : MapInfo->BravoSpawns;
	// Safest spawn: the one whose nearest living enemy is farthest away (avoids spawning into a firefight).
	const double Now = GetWorld()->GetTimeSeconds();
	int32 BestIndex = FMath::RandRange(0, Points.Num() - 1);
	float BestScore = -TNumericLimits<float>::Max();
	for (int32 i = 0; i < Points.Num(); ++i)
	{
		// Finite "no enemy" distance: FLT_MAX + noise == FLT_MAX would make every spawn tie and stack on spawn 0.
		float Nearest = NoEnemyDistanceCm;
		for (const ACedarCharacter* S : Soldiers)
		{
			if (S && !S->IsDead() && S->GetTeam() != Team)
			{
				Nearest = FMath::Min(Nearest, FVector::Dist(Points[i], S->GetActorLocation()));
			}
		}
		const double* Used = SpawnUsedTime.Find(Points[i]);
		const float RecentPenalty = (Used && Now - *Used < SpawnReuseS) ? SpawnReusePenaltyCm : 0.f;
		const float Score = Nearest - RecentPenalty + FMath::FRandRange(0.f, 500.f);
		if (Score > BestScore)
		{
			BestScore = Score;
			BestIndex = i;
		}
	}
	SpawnUsedTime.Add(Points[BestIndex], Now);   // teammates spawning together spread over the team's points
	return Points[BestIndex];
}

void ACedarTDMGameMode::SpawnSlot(int32 SlotIndex)
{
	if (bMatchOver || !Slots.IsValidIndex(SlotIndex))
	{
		return;
	}
	FCedarSlot& Slot = Slots[SlotIndex];
	AController* C = Slot.Controller.Get();
	if (C == nullptr)
	{
		return;
	}
	const FVector Location = ChooseSpawn(Slot.Team) + FVector(0.f, 0.f, SpawnHeightCm);
	const FVector Facing = (Slot.Team == ECedarTeam::Alpha ? MapInfo->BravoSpawns[0] : MapInfo->AlphaSpawns[0]) - Location;
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButAlwaysSpawn;
	ACedarCharacter* Pawn = GetWorld()->SpawnActor<ACedarCharacter>(ACedarCharacter::StaticClass(), Location,
		FRotator(0.f, Facing.Rotation().Yaw, 0.f), Params);
	if (Pawn == nullptr)
	{
		return;
	}
	FCedarSoldierLook Look;
	Look.Mesh = Slot.Team == ECedarTeam::Alpha ? MapInfo->AlphaMesh : MapInfo->BravoMesh;
	Look.AnimClass = MapInfo->SoldierAnimClass;
	for (UStaticMesh* M : MapInfo->WeaponMeshes)
	{
		Look.WeaponMeshes.Add(M);
	}
	Pawn->InitSoldier(Slot.Team, Look);
	C->Possess(Pawn);
	C->SetControlRotation(Pawn->GetActorRotation());
	Slot.Pawn = Pawn;
	Soldiers.Add(Pawn);
	if (AutoTestSeconds > 0.f && SlotIndex == 0)
	{
		if (APlayerController* Viewer = UGameplayStatics::GetPlayerController(this, 0))
		{
			Viewer->SetViewTargetWithBlend(Pawn);
		}
	}
}

void ACedarTDMGameMode::ReportGunshot(ACedarCharacter* Shooter)
{
	FCedarNoise Noise;
	Noise.Location = Shooter->GetActorLocation();
	Noise.Time = GetWorld()->GetTimeSeconds();
	Noise.Team = Shooter->GetTeam();
	Noises.Add(Noise);
}

void ACedarTDMGameMode::ReportDamage(ACedarCharacter* Victim, ACedarCharacter* Attacker)
{
	if (ACedarAIController* Bot = Cast<ACedarAIController>(Victim->GetController()))
	{
		Bot->NotifyDamaged(Attacker);
	}
}

void ACedarTDMGameMode::ReportKill(ACedarCharacter* Victim, AController* Killer, bool bHeadshot)
{
	if (bMatchOver)
	{
		return;   // kills after the final one do not count
	}
	const int32 VictimSlot = FindSlot(Victim->GetController());
	const int32 KillerSlot = FindSlot(Killer);
	Soldiers.Remove(Victim);
	Victim->SetLifeSpan(CorpseLifeS);
	if (Slots.IsValidIndex(VictimSlot))
	{
		++Slots[VictimSlot].Deaths;
		if (Victim->IsPlayerControlled())
		{
			LastPlayerKilledBy = Slots.IsValidIndex(KillerSlot) ? Slots[KillerSlot].Name : TEXT("Enemy");
			PlayerDeathTime = GetWorld()->GetTimeSeconds();
			bPlayerKilledByHeadshot = bHeadshot;
		}
		FTimerHandle Handle;
		GetWorldTimerManager().SetTimer(Handle, FTimerDelegate::CreateUObject(this, &ACedarTDMGameMode::SpawnSlot, VictimSlot),
			CedarGame::RespawnDelayS, false);
	}
	if (Slots.IsValidIndex(KillerSlot) && Slots.IsValidIndex(VictimSlot) && Slots[KillerSlot].Team != Slots[VictimSlot].Team)
	{
		FCedarSlot& K = Slots[KillerSlot];
		++K.Kills;
		K.Headshots += bHeadshot ? 1 : 0;
		++Scores[TeamIndex(K.Team)];
		AddFeed(FString::Printf(TEXT("%s %s %s"), *K.Name, bHeadshot ? TEXT("[HEADSHOT]") : TEXT(">"), *Slots[VictimSlot].Name));
		if (Killer && Killer->IsPlayerController())
		{
			LastPlayerVictim = Slots[VictimSlot].Name;
			PlayerKillTime = GetWorld()->GetTimeSeconds();
			bPlayerKillHeadshot = bHeadshot;
			if (UCedarAudioSubsystem* Audio = GetWorld()->GetSubsystem<UCedarAudioSubsystem>())
			{
				Audio->Play2D(ECedarSound::KillConfirm, 0.7f);
			}
		}
		if (Scores[TeamIndex(K.Team)] >= CedarGame::KillsToWin)
		{
			EndMatch(K.Team);
		}
	}
}

int32 ACedarTDMGameMode::FindSlot(const AController* C) const
{
	return C == nullptr ? INDEX_NONE : Slots.IndexOfByPredicate([C](const FCedarSlot& S) { return S.Controller.Get() == C; });
}

void ACedarTDMGameMode::AddFeed(const FString& Line)
{
	Feed.Add({ Line, GetWorld()->GetTimeSeconds() });
	if (Feed.Num() > FeedMax)
	{
		Feed.RemoveAt(0);
	}
	UE_LOG(LogCedarMatch, Warning, TEXT("CEDAR_FEED %s"), *Line);
}

void ACedarTDMGameMode::Callout(ACedarAIController* Bot, const TCHAR* What)
{
	const int32 Slot = FindSlot(Bot);
	if (Slots.IsValidIndex(Slot) && Slots[Slot].Team == ECedarTeam::Alpha && MapInfo)
	{
		// Only the player's team is heard on the radio.
		const FName Zone = Bot->GetPawn() ? MapInfo->ZoneNear(Bot->GetPawn()->GetActorLocation()) : NAME_None;
		AddFeed(FString::Printf(TEXT("%s: %s (%s)"), *Slots[Slot].Name, What, *Zone.ToString()));
	}
}

void ACedarTDMGameMode::ShareContact(ECedarTeam Team, const FVector& Location, ACedarAIController* Reporter)
{
	const int32 Idx = TeamIndex(Team);
	const double Now = GetWorld()->GetTimeSeconds();
	const bool bFresh = Now - TeamContactTime[Idx] > ContactMemoryS;
	TeamContact[Idx] = Location;
	TeamContactTime[Idx] = Now;
	if (bFresh && Reporter && MapInfo)
	{
		AddFeed(FString::Printf(TEXT("Contact at %s"), *MapInfo->ZoneNear(Location).ToString()));
	}
}

bool ACedarTDMGameMode::GetTeamContact(ECedarTeam Team, FVector& OutLocation) const
{
	const int32 Idx = TeamIndex(Team);
	if (GetWorld()->GetTimeSeconds() - TeamContactTime[Idx] > ContactMemoryS)
	{
		return false;
	}
	OutLocation = TeamContact[Idx];
	return true;
}

FVector ACedarTDMGameMode::PickPatrolPoint(ECedarTeam Team) const
{
	if (MapInfo == nullptr || MapInfo->PatrolPoints.Num() == 0)
	{
		return FVector::ZeroVector;
	}
	// Bias toward the enemy's half: pick two candidates and keep the one closer to the enemy spawns.
	const FVector EnemySide = (Enemy(Team) == ECedarTeam::Alpha ? MapInfo->AlphaSpawns : MapInfo->BravoSpawns)[0];
	const FVector A = MapInfo->PatrolPoints[FMath::RandRange(0, MapInfo->PatrolPoints.Num() - 1)];
	const FVector B = MapInfo->PatrolPoints[FMath::RandRange(0, MapInfo->PatrolPoints.Num() - 1)];
	return FVector::DistSquared(A, EnemySide) < FVector::DistSquared(B, EnemySide) ? A : B;
}

bool ACedarTDMGameMode::IsCoverFree(int32 Index, const AController* Asker) const
{
	const TWeakObjectPtr<AController>* Owner = CoverOwners.Find(Index);
	return Owner == nullptr || !Owner->IsValid() || Owner->Get() == Asker;
}

void ACedarTDMGameMode::ReserveCover(int32 Index, AController* Owner) { CoverOwners.Add(Index, Owner); }

void ACedarTDMGameMode::ReleaseCover(int32 Index, AController* Owner)
{
	if (const TWeakObjectPtr<AController>* Current = CoverOwners.Find(Index); Current && Current->Get() == Owner)
	{
		CoverOwners.Remove(Index);
	}
}

float ACedarTDMGameMode::GetTimeLeft() const
{
	if (!bMatchStarted)
	{
		return CedarGame::MatchLengthS;
	}
	return FMath::Max(0.f, CedarGame::MatchLengthS - static_cast<float>(GetWorld()->GetTimeSeconds() - MatchStartTime));
}

void ACedarTDMGameMode::EndMatch(ECedarTeam InWinner)
{
	if (bMatchOver)
	{
		return;
	}
	bMatchOver = true;
	Winner = InWinner;
	UE_LOG(LogCedarMatch, Warning, TEXT("CEDAR_MATCH over winner=%d score=%d-%d"), static_cast<int32>(Winner),
		Scores[0], Scores[1]);
}

void ACedarTDMGameMode::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const double Now = GetWorld()->GetTimeSeconds();
	Noises.RemoveAll([Now](const FCedarNoise& N) { return Now - N.Time > NoiseMemoryS; });
	Feed.RemoveAll([Now](const FCedarFeedLine& F) { return Now - F.Time > FeedLifeS; });
	if (!bMatchStarted)
	{
		return;
	}
	if (!bMatchOver && MapInfo && GetTimeLeft() <= 0.f)
	{
		const ECedarTeam Lead = Scores[0] == Scores[1] ? ECedarTeam::None
			: (Scores[0] > Scores[1] ? ECedarTeam::Alpha : ECedarTeam::Bravo);
		EndMatch(Lead);
	}
	if (AutoTestSeconds > 0.f)
	{
		TickAutoTest();
	}
}

void ACedarTDMGameMode::TickAutoTest()
{
	const double Elapsed = GetWorld()->GetTimeSeconds() - MatchStartTime;
	if (Elapsed >= NextAutoTestLog)
	{
		NextAutoTestLog = Elapsed + AutoTestLogIntervalS;
		LogAutoTestSummary();
	}
	if (Elapsed >= AutoTestSeconds || bMatchOver)
	{
		LogAutoTestSummary();
		UE_LOG(LogCedarMatch, Warning, TEXT("CEDAR_TEST_DONE elapsed=%.0f"), Elapsed);
		FGenericPlatformMisc::RequestExit(false);
		AutoTestSeconds = 0.f;
	}
}

void ACedarTDMGameMode::LogAutoTestSummary() const
{
	int32 States[8] = {};
	int32 Stuck = 0, Fired = 0, Hit = 0, FailedMoves = 0;
	float WalkedM = 0.f;
	for (const FCedarSlot& S : Slots)
	{
		if (const ACedarAIController* Bot = Cast<ACedarAIController>(S.Controller.Get()))
		{
			++States[FMath::Clamp(static_cast<int32>(Bot->GetBotState()), 0, 7)];
			Stuck += Bot->GetStuckCount();
			FailedMoves += Bot->GetFailedMoves();
			WalkedM += Bot->GetDistanceWalkedCm() / 100.f;
		}
		if (const ACedarCharacter* P = S.Pawn.Get())
		{
			Fired += P->GetWeapons()->GetShotsFired();
			Hit += P->GetWeapons()->GetShotsHit();
		}
	}
	UE_LOG(LogCedarMatch, Warning,
		TEXT("CEDAR_TEST t=%.0f score=%d-%d alive=%d shots=%d hits=%d stuck=%d failedmoves=%d walked_m=%.0f states[patrol,engage,takecover,incover,flank,suppress,hunt,retreat]=%d,%d,%d,%d,%d,%d,%d,%d"),
		GetWorld()->GetTimeSeconds() - MatchStartTime, Scores[0], Scores[1], Soldiers.Num(), Fired, Hit, Stuck, FailedMoves, WalkedM,
		States[0], States[1], States[2], States[3], States[4], States[5], States[6], States[7]);
}
