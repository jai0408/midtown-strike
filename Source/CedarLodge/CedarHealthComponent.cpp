#include "CedarHealthComponent.h"

#include "CedarTypes.h"
#include "Engine/World.h"

UCedarHealthComponent::UCedarHealthComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickInterval = 0.1f;   // regen does not need per-frame precision
	Health = CedarGame::MaxHealth;
}

float UCedarHealthComponent::GetTimeSinceHit() const
{
	const UWorld* World = GetWorld();
	return World ? static_cast<float>(World->GetTimeSeconds() - LastHitTime) : 1000.f;
}

float UCedarHealthComponent::ApplyHit(float Damage, bool bHeadshot, AController* Instigator)
{
	if (bDead || Damage <= 0.f)
	{
		return 0.f;
	}
	const float AbsorbShare = bHeadshot ? CedarGame::ArmorHeadAbsorb : CedarGame::ArmorBodyAbsorb;
	const float ToArmor = FMath::Min(Armor, Damage * AbsorbShare);
	Armor -= ToArmor;
	const float ToHealth = FMath::Min(Health, Damage - ToArmor);
	Health -= ToHealth;
	LastHitTime = GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0;
	if (Health <= KINDA_SMALL_NUMBER)
	{
		Health = 0.f;
		bDead = true;
		OnDeath.Broadcast(Instigator, bHeadshot);
	}
	return ToHealth;
}

void UCedarHealthComponent::AddArmor(float Amount)
{
	Armor = FMath::Clamp(Armor + Amount, 0.f, CedarGame::MaxArmor);
}

void UCedarHealthComponent::ResetForRespawn()
{
	Health = CedarGame::MaxHealth;
	Armor = 0.f;
	bDead = false;
	LastHitTime = -1000.0;
}

void UCedarHealthComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	if (bDead || Health >= CedarGame::MaxHealth || GetTimeSinceHit() < CedarGame::RegenDelayS)
	{
		return;
	}
	Health = FMath::Min(CedarGame::MaxHealth, Health + CedarGame::RegenPerS * DeltaTime);
}
