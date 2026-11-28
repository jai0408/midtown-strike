#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "CedarHealthComponent.generated.h"

DECLARE_MULTICAST_DELEGATE_TwoParams(FCedarOnDeath, AController* /*Killer*/, bool /*bHeadshot*/);

/** Health that regenerates after a few seconds out of combat, plus armor that only pickups refill. */
UCLASS(ClassGroup = (Cedar), meta = (BlueprintSpawnableComponent))
class CEDARLODGE_API UCedarHealthComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UCedarHealthComponent();

	/** Applies a hit; returns the health actually removed. Armor soaks part of it. */
	float ApplyHit(float Damage, bool bHeadshot, AController* Instigator);
	void AddArmor(float Amount);
	void ResetForRespawn();

	float GetHealth() const { return Health; }
	float GetArmor() const { return Armor; }
	bool IsDead() const { return bDead; }
	/** Seconds since this character was last damaged (large when never hit). */
	float GetTimeSinceHit() const;

	FCedarOnDeath OnDeath;

protected:
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

private:
	float Health = 0.f;
	float Armor = 0.f;
	double LastHitTime = -1000.0;
	bool bDead = false;
};
