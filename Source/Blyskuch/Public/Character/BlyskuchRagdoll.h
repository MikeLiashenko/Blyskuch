// Ragdolls for the Rocketbox people (Jack, pedestrians): their meshes come without physics assets, so a simple one is
// built at runtime from the Bip01 skeleton - capsules on the pelvis, chest, head, upper/lower arms and legs, joined by
// cone-limited joints.
#pragma once

#include "CoreMinimal.h"

class USkeletalMesh;
class UPhysicsAsset;
class USkeletalMeshComponent;

namespace BlyskuchRagdoll
{
	/** physics asset for a Bip01 skeleton (cached per mesh; nullptr if the bones are missing) */
	BLYSKUCH_API UPhysicsAsset* Get(USkeletalMesh* Mesh);

	/** turn the mesh into a ragdoll thrown with Velocity (cm/s); false if no physics asset could be built */
	BLYSKUCH_API bool Throw(USkeletalMeshComponent* Mesh, const FVector& Velocity, const FVector& Spin = FVector::ZeroVector);
}
