#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "BlyskuchIslandBuilder.generated.h"

class UMaterialInterface;

/**
 * Editor-only helpers that assemble the Bliskuch Island level from generated data
 * (see Tools/island). Called from Tools/island/ue_island_build.py.
 */
UCLASS()
class UBlyskuchIslandBuilder : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/** Remove everything from the current editor level (fresh rebuild). */
	UFUNCTION(BlueprintCallable, Category = "Blyskuch|Island")
	static void ClearLevel();

	/** Create the island landscape from a raw little-endian uint16 heightmap (Size x Size). */
	UFUNCTION(BlueprintCallable, Category = "Blyskuch|Island")
	static bool CreateLandscape(const FString& HeightFile, int32 Size, float XYScaleCm, float ZScaleCm, UMaterialInterface* Material,
		int32 NumSubsections = 0, int32 WorldPartitionGridSize = 2, bool bAlwaysLoaded = true);

	/**
	 * Spawn instances from a CSV of "Mesh,Xcm,Ycm,Zcm,YawDeg,Scale" lines. Meshes are looked up in the
	 * given content folders. Many instances -> one actor per mesh with ISM components per 2 km tile.
	 */
	UFUNCTION(BlueprintCallable, Category = "Blyskuch|Island")
	static int32 SpawnInstances(const FString& CsvFile, const TArray<FString>& MeshFolders);

	/** Sun, sky atmosphere, sky light, volumetric clouds, height fog, post process and the ocean plane. */
	UFUNCTION(BlueprintCallable, Category = "Blyskuch|Island")
	static void SetupEnvironment(UMaterialInterface* OceanMaterial, UMaterialInterface* SeabedMaterial);

	/** World settings: island game mode, no precomputed lighting, player start. */
	UFUNCTION(BlueprintCallable, Category = "Blyskuch|Island")
	static void SetupGameplay(FVector PlayerStart, FRotator PlayerStartRotation);
};
