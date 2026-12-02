#include "CedarMapInfo.h"

#include "Animation/AnimInstance.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"

ACedarMapInfo::ACedarMapInfo()
{
	PrimaryActorTick.bCanEverTick = false;
	SetHidden(true);
}

FName ACedarMapInfo::ZoneNear(const FVector& Location) const
{
	FName Best = NAME_None;
	float BestDistSq = TNumericLimits<float>::Max();
	for (int32 i = 0; i < PatrolPoints.Num() && i < PatrolZoneNames.Num(); ++i)
	{
		const float DistSq = FVector::DistSquared2D(PatrolPoints[i], Location);
		if (DistSq < BestDistSq)
		{
			BestDistSq = DistSq;
			Best = PatrolZoneNames[i];
		}
	}
	return Best;
}
