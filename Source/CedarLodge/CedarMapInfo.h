#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "CedarMapInfo.generated.h"

class UStaticMesh;
class USkeletalMesh;

USTRUCT(BlueprintType)
struct FCedarCoverPoint
{
	GENERATED_BODY()

	/** Where a soldier stands to use the cover (UE world space, on the ground). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite)
	FVector Location = FVector::ZeroVector;
	/** Points away from the cover object; the protected direction is -Normal. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite)
	FVector Normal = FVector::ForwardVector;
	/** True for tall cover (stand behind it); false for low cover (crouch behind it). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite)
	bool bStanding = true;
	UPROPERTY(EditAnywhere, BlueprintReadWrite)
	FName Zone;
};

/**
 * Placed in L_CedarLodge by Scripts/ue_build.py. Holds everything the Team Deathmatch mode needs from the generated
 * map (spawns, cover, patrol points) and the soldier/weapon assets, so they are cooked into the phone build.
 */
UCLASS()
class CEDARLODGE_API ACedarMapInfo : public AActor
{
	GENERATED_BODY()

public:
	ACedarMapInfo();

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Cedar")
	TArray<FVector> AlphaSpawns;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Cedar")
	TArray<FVector> BravoSpawns;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Cedar")
	TArray<FVector> PatrolPoints;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Cedar")
	TArray<FName> PatrolZoneNames;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Cedar")
	TArray<FCedarCoverPoint> CoverPoints;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Cedar")
	TObjectPtr<USkeletalMesh> AlphaMesh;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Cedar")
	TObjectPtr<USkeletalMesh> BravoMesh;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Cedar")
	TSubclassOf<UAnimInstance> SoldierAnimClass;
	/** Indexed by ECedarWeapon: rifle, pistol, sniper, knife. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Cedar")
	TArray<TObjectPtr<UStaticMesh>> WeaponMeshes;

	/** Name of the patrol zone nearest to a point, for bot radio callouts. */
	FName ZoneNear(const FVector& Location) const;
};
