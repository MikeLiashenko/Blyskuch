#include "BlyskuchIslandBuilder.h"

#include "Editor.h"
#include "EngineUtils.h"
#include "Misc/FileHelper.h"
#include "Landscape.h"
#include "LandscapeSubsystem.h"
#include "LandscapeStreamingProxy.h"
#include "LandscapeInfo.h"
#include "LandscapeProxy.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/DirectionalLight.h"
#include "Engine/SkyLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/PostProcessVolume.h"
#include "GameFramework/WorldSettings.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/VolumetricCloudComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/Brush.h"
#include "GameFramework/PlayerStart.h"
#include "GameFramework/GameModeBase.h"
#include "Materials/MaterialInterface.h"

DEFINE_LOG_CATEGORY_STATIC(LogBlyskuchIsland, Log, All);

namespace
{
	UWorld* EdWorld()
	{
		return GEditor ? GEditor->GetEditorWorldContext().World() : nullptr;
	}

	template <class T>
	T* SpawnNamed(UWorld* World, const TCHAR* Label, const FString& Folder, const FVector& Loc = FVector::ZeroVector, const FRotator& Rot = FRotator::ZeroRotator)
	{
		FActorSpawnParameters P;
		P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		T* A = World->SpawnActor<T>(Loc, Rot, P);
		if (A)
		{
			A->SetActorLabel(Label);
			A->SetFolderPath(*Folder);
			if (World->IsPartitionedWorld())
			{
				A->SetIsSpatiallyLoaded(false);   // environment / instance tiles: always loaded for now
			}
		}
		return A;
	}

	enum class EKind : uint8 { Building, Tree, Small, Rock, Road };

	EKind Classify(const FString& Name)
	{
		if (Name.StartsWith(TEXT("SM_Road")) || Name.StartsWith(TEXT("SM_River"))) return EKind::Road;
		if (Name.StartsWith(TEXT("SM_Tree")) || Name.StartsWith(TEXT("SM_Conifer")) || Name.StartsWith(TEXT("SM_Palm"))) return EKind::Tree;
		if (Name.StartsWith(TEXT("SM_Bush")) || Name.StartsWith(TEXT("SM_Grass")) || Name.StartsWith(TEXT("SM_Umbrellas")) || Name.StartsWith(TEXT("SM_Lifeguard")) || Name.StartsWith(TEXT("SM_StreetLamp"))) return EKind::Small;
		if (Name.StartsWith(TEXT("SM_Rock"))) return EKind::Rock;
		return EKind::Building;
	}

	struct FInst
	{
		FTransform T;
	};
}

void UBlyskuchIslandBuilder::ClearLevel()
{
	UWorld* World = EdWorld();
	if (!World) return;
	TArray<AActor*> ToDestroy;
	for (TActorIterator<AActor> It(World); It; ++It)
	{
		AActor* A = *It;
		if (A == nullptr || A->IsA<AWorldSettings>() || A->IsA<ABrush>()) continue;
		if (A->GetClass()->GetName().Contains(TEXT("Brush"))) continue;
		ToDestroy.Add(A);
	}
	for (AActor* A : ToDestroy)
	{
		World->EditorDestroyActor(A, true);
	}
	UE_LOG(LogBlyskuchIsland, Display, TEXT("Cleared %d actors"), ToDestroy.Num());
}

bool UBlyskuchIslandBuilder::CreateLandscape(const FString& HeightFile, int32 Size, float XYScaleCm, float ZScaleCm, UMaterialInterface* Material,
	int32 NumSubsections, int32 WorldPartitionGridSize, bool bAlwaysLoaded)
{
	UWorld* World = EdWorld();
	if (!World) return false;

	TArray<uint8> Bytes;
	if (!FFileHelper::LoadFileToArray(Bytes, *HeightFile) || Bytes.Num() != Size * Size * 2)
	{
		UE_LOG(LogBlyskuchIsland, Error, TEXT("Bad heightmap %s (%d bytes)"), *HeightFile, Bytes.Num());
		return false;
	}
	TArray<uint16> Heights;
	Heights.SetNumUninitialized(Size * Size);
	FMemory::Memcpy(Heights.GetData(), Bytes.GetData(), Bytes.Num());

	const int32 Quads = Size - 1;
	int32 SubsectionQuads = 255, NumSub = 1;
	if (NumSubsections == 2 && Quads % 510 == 0)
	{
		NumSub = 2;
	}
	else if (Quads % 255 != 0)
	{
		SubsectionQuads = 127; NumSub = 2;
		check(Quads % 254 == 0);
	}

	const FVector Loc(-Quads * XYScaleCm * 0.5, -Quads * XYScaleCm * 0.5, 0.0);
	ALandscape* Landscape = World->SpawnActor<ALandscape>(Loc, FRotator::ZeroRotator);
	Landscape->LandscapeMaterial = Material;
	Landscape->SetActorRelativeScale3D(FVector(XYScaleCm, XYScaleCm, ZScaleCm));
	Landscape->StaticLightingLOD = 2;

	TMap<FGuid, TArray<uint16>> HeightDataPerLayers;
	TMap<FGuid, TArray<FLandscapeImportLayerInfo>> MaterialLayerDataPerLayers;
	HeightDataPerLayers.Add(FGuid(), MoveTemp(Heights));
	MaterialLayerDataPerLayers.Add(FGuid(), TArray<FLandscapeImportLayerInfo>());

	Landscape->Import(FGuid::NewGuid(), 0, 0, Quads, Quads, NumSub, SubsectionQuads, HeightDataPerLayers, TEXT(""),
		MaterialLayerDataPerLayers, ELandscapeImportAlphamapType::Additive, TArrayView<const FLandscapeLayer>());

	ULandscapeInfo* Info = Landscape->GetLandscapeInfo();
	if (!Info)
	{
		UE_LOG(LogBlyskuchIsland, Error, TEXT("Landscape info missing after import"));
		return false;
	}
	Landscape->SetActorLabel(TEXT("World_Landscape"));
	Info->UpdateLayerInfoMap(Landscape);
	Info->ForceLayersFullUpdate();
	UE_LOG(LogBlyskuchIsland, Display, TEXT("Landscape created %dx%d (%d subsections of %d quads)"), Size, Size, NumSub, SubsectionQuads);

	if (World->IsPartitionedWorld() && WorldPartitionGridSize > 0)
	{
		if (ULandscapeSubsystem* LS = World->GetSubsystem<ULandscapeSubsystem>())
		{
			LS->ChangeGridSize(Info, (uint32)WorldPartitionGridSize);
		}
		int32 NumProxies = 0;
		Info->ForEachLandscapeProxy([&](ALandscapeProxy* Proxy)
		{
			if (Proxy->IsA<ALandscapeStreamingProxy>())
			{
				++NumProxies;
				if (bAlwaysLoaded)
				{
					Proxy->SetIsSpatiallyLoaded(false);
				}
			}
			return true;
		});
		UE_LOG(LogBlyskuchIsland, Display, TEXT("Landscape partitioned into %d streaming proxies"), NumProxies);
	}
	return true;
}

int32 UBlyskuchIslandBuilder::SpawnInstances(const FString& CsvFile, const TArray<FString>& MeshFolders)
{
	UWorld* World = EdWorld();
	if (!World) return 0;

	TArray<FString> Lines;
	if (!FFileHelper::LoadFileToStringArray(Lines, *CsvFile))
	{
		UE_LOG(LogBlyskuchIsland, Error, TEXT("Cannot read %s"), *CsvFile);
		return 0;
	}

	// mesh -> tile -> transforms
	TMap<FString, TMap<FIntPoint, TArray<FTransform>>> Groups;
	const double Tile = 204800.0;
	for (const FString& Line : Lines)
	{
		TArray<FString> P;
		Line.ParseIntoArray(P, TEXT(","));
		if (P.Num() < 6) continue;
		const FVector Pos(FCString::Atod(*P[1]), FCString::Atod(*P[2]), FCString::Atod(*P[3]));
		const float Yaw = FCString::Atof(*P[4]);
		const float S = FCString::Atof(*P[5]);
		const FIntPoint Key(FMath::FloorToInt(Pos.X / Tile), FMath::FloorToInt(Pos.Y / Tile));
		Groups.FindOrAdd(P[0]).FindOrAdd(Key).Add(FTransform(FRotator(0, Yaw, 0), Pos, FVector(S)));
	}

	int32 Total = 0;
	for (auto& MeshPair : Groups)
	{
		const FString& Name = MeshPair.Key;
		UStaticMesh* Mesh = nullptr;
		for (const FString& Folder : MeshFolders)
		{
			Mesh = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("%s/%s.%s"), *Folder, *Name, *Name));
			if (Mesh) break;
		}
		if (!Mesh)
		{
			UE_LOG(LogBlyskuchIsland, Warning, TEXT("Mesh %s not found"), *Name);
			continue;
		}
		const EKind Kind = Classify(Name);
		int32 Count = 0;
		for (auto& T : MeshPair.Value) Count += T.Value.Num();

		const FString Folder = Kind == EKind::Road ? TEXT("Island/Roads") : Kind == EKind::Building ? TEXT("Island/Buildings")
			: Kind == EKind::Tree ? TEXT("Island/Vegetation") : TEXT("Island/Props");

		if (Count == 1)
		{
			const FTransform& T = MeshPair.Value.CreateIterator()->Value[0];
			AStaticMeshActor* A = SpawnNamed<AStaticMeshActor>(World, *Name, Folder, T.GetLocation(), T.Rotator());
			A->SetActorScale3D(T.GetScale3D());
			A->GetStaticMeshComponent()->SetStaticMesh(Mesh);
			A->GetStaticMeshComponent()->SetCollisionEnabled(Kind == EKind::Road || Kind == EKind::Building ? ECollisionEnabled::QueryAndPhysics : ECollisionEnabled::NoCollision);
			Total += 1;
			continue;
		}

		AActor* Actor = SpawnNamed<AActor>(World, *FString::Printf(TEXT("ISM_%s"), *Name.RightChop(3)), Folder);
		USceneComponent* Root = NewObject<USceneComponent>(Actor, TEXT("Root"), RF_Transactional);
		Root->SetMobility(EComponentMobility::Static);
		Actor->SetRootComponent(Root);
		Actor->AddInstanceComponent(Root);
		Root->RegisterComponent();

		for (auto& TilePair : MeshPair.Value)
		{
			const FName CompName(*FString::Printf(TEXT("ISM_%d_%d"), TilePair.Key.X + 8, TilePair.Key.Y + 8));
			UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(Actor, CompName, RF_Transactional);
			C->SetStaticMesh(Mesh);
			C->SetMobility(EComponentMobility::Static);
			C->SetupAttachment(Root);
			const bool bCollide = Kind == EKind::Building;
			C->SetCollisionEnabled(bCollide ? ECollisionEnabled::QueryAndPhysics : ECollisionEnabled::NoCollision);
			C->SetCanEverAffectNavigation(false);
			switch (Kind)
			{
			case EKind::Small: C->SetCullDistances(0, 70000); break;
			case EKind::Rock:  C->SetCullDistances(0, Name.EndsWith(TEXT("_A")) ? 120000 : 0); break;
			default: break;
			}
			Actor->AddInstanceComponent(C);
			C->RegisterComponent();
			C->AddInstances(TilePair.Value, false, true, false);
			Total += TilePair.Value.Num();
		}
		UE_LOG(LogBlyskuchIsland, Display, TEXT("%s: %d instances"), *Name, Count);
	}
	UE_LOG(LogBlyskuchIsland, Display, TEXT("Spawned %d instances from %s"), Total, *CsvFile);
	return Total;
}

void UBlyskuchIslandBuilder::SetupEnvironment(UMaterialInterface* OceanMaterial, UMaterialInterface* SeabedMaterial)
{
	UWorld* World = EdWorld();
	if (!World) return;
	const FString F = TEXT("Island/Environment");

	// Sun: mid/late afternoon from the south-west (lower sun = longer shadows, more relief), warm white.
	// Clouds cast moving shadows on the ground - the single biggest cue of real aerial photos.
	ADirectionalLight* Sun = SpawnNamed<ADirectionalLight>(World, TEXT("Sun"), F, FVector(0, 0, 100000), FRotator(-31.f, 35.f, 0.f));
	if (UDirectionalLightComponent* L = Cast<UDirectionalLightComponent>(Sun->GetLightComponent()))
	{
		L->SetMobility(EComponentMobility::Movable);
		L->SetIntensity(10.0f);
		L->SetLightColor(FLinearColor(1.0f, 0.95f, 0.88f));
		L->SetAtmosphereSunLight(true);
		L->SetDynamicShadowCascades(4);
		L->SetLightSourceAngle(0.53f);
		L->bCastCloudShadows = true;
		L->CloudShadowStrength = 0.55f;
		L->CloudShadowOnSurfaceStrength = 0.7f;
		L->CloudShadowOnAtmosphereStrength = 0.5f;
	}

	AActor* Sky = SpawnNamed<AActor>(World, TEXT("SkyAtmosphere"), F);
	{
		USkyAtmosphereComponent* C = NewObject<USkyAtmosphereComponent>(Sky, TEXT("SkyAtmosphere"), RF_Transactional);
		Sky->SetRootComponent(C);
		Sky->AddInstanceComponent(C);
		C->RegisterComponent();
	}

	ASkyLight* SkyLight = SpawnNamed<ASkyLight>(World, TEXT("SkyLight"), F, FVector(0, 0, 50000));
	if (USkyLightComponent* C = SkyLight->GetLightComponent())
	{
		C->SetMobility(EComponentMobility::Movable);
		C->bRealTimeCapture = true;
		C->SetIntensity(1.45f);   // open-sky fill so shadows read blue-grey, not black
		C->RecaptureSky();
	}

	AActor* Clouds = SpawnNamed<AActor>(World, TEXT("VolumetricClouds"), F);
	{
		UVolumetricCloudComponent* C = NewObject<UVolumetricCloudComponent>(Clouds, TEXT("VolumetricCloud"), RF_Transactional);
		Clouds->SetRootComponent(C);
		Clouds->AddInstanceComponent(C);
		C->RegisterComponent();
		if (UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/EngineSky/VolumetricClouds/m_SimpleVolumetricCloud_Inst.m_SimpleVolumetricCloud_Inst")))
		{
			C->SetMaterial(M);
		}
		C->SetLayerBottomAltitude(1.6f);   // fair-weather cumulus base
		C->SetLayerHeight(3.4f);    // cumulus tops ~5 km
	}

	AExponentialHeightFog* Fog = SpawnNamed<AExponentialHeightFog>(World, TEXT("HeightFog"), F);
	if (UExponentialHeightFogComponent* C = Fog->GetComponent())
	{
		C->SetFogDensity(0.0011f);
		C->SetFogHeightFalloff(0.2f);
		C->SetStartDistance(3000.f);
		C->SetDirectionalInscatteringExponent(6.0f);
		C->SetVolumetricFog(false);
	}

	APostProcessVolume* PP = SpawnNamed<APostProcessVolume>(World, TEXT("PostProcess"), F);
	PP->bUnbound = true;
	FPostProcessSettings& S = PP->Settings;
	S.bOverride_AutoExposureMethod = true;
	S.AutoExposureMethod = EAutoExposureMethod::AEM_Manual;
	S.bOverride_AutoExposureApplyPhysicalCameraExposure = true;
	S.AutoExposureApplyPhysicalCameraExposure = false;
	S.bOverride_AutoExposureBias = true;
	S.AutoExposureBias = 0.5f;
	S.bOverride_BloomIntensity = true;
	S.BloomIntensity = 0.5f;
	S.bOverride_VignetteIntensity = true;
	S.VignetteIntensity = 0.32f;
	S.bOverride_ColorSaturation = true;
	S.ColorSaturation = FVector4(1.0, 1.0, 1.0, 1.0);
	S.bOverride_ColorContrast = true;
	S.ColorContrast = FVector4(1.05, 1.05, 1.05, 1.0);
	// camera / lens imperfections that real photos have
	S.bOverride_FilmGrainIntensity = true;
	S.FilmGrainIntensity = 0.12f;
	S.bOverride_SceneFringeIntensity = true;
	S.SceneFringeIntensity = 0.35f;
	S.bOverride_LensFlareIntensity = true;
	S.LensFlareIntensity = 0.12f;
	S.bOverride_LocalExposureHighlightContrastScale = true;
	S.LocalExposureHighlightContrastScale = 0.8f;
	S.bOverride_LocalExposureShadowContrastScale = true;
	S.LocalExposureShadowContrastScale = 0.72f;
	S.bOverride_LumenFinalGatherQuality = true;
	S.LumenFinalGatherQuality = 2.0f;
	S.bOverride_LumenReflectionQuality = true;
	S.LumenReflectionQuality = 2.0f;
	S.bOverride_DynamicGlobalIlluminationMethod = true;
	S.DynamicGlobalIlluminationMethod = EDynamicGlobalIlluminationMethod::Lumen;
	S.bOverride_ReflectionMethod = true;
	S.ReflectionMethod = EReflectionMethod::Lumen;

	// Ocean: tiles of the Single Layer Water plane. Inner 3x3 grid of 60 km tiles (normal wave tiling),
	// outer ring of 180 km tiles so the edge never reaches the horizon. (One giant plane breaks SLW.)
	if (UStaticMesh* Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane")))
	{
		auto AddTile = [&](double CX, double CY, double ScaleM, int32 Index)
		{
			AStaticMeshActor* Tile = SpawnNamed<AStaticMeshActor>(World, *FString::Printf(TEXT("Ocean_%02d"), Index), F, FVector(CX, CY, 0.0));
			UStaticMeshComponent* C = Tile->GetStaticMeshComponent();
			C->SetStaticMesh(Plane);
			C->SetMaterial(0, OceanMaterial);
			C->SetCastShadow(false);
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Tile->SetActorScale3D(FVector(ScaleM, ScaleM, 1.0));
		};
		int32 Index = 0;
		const double Inner = 6000000.0; // 60 km in cm
		for (int32 X = -1; X <= 1; ++X)
			for (int32 Y = -1; Y <= 1; ++Y)
				AddTile(X * Inner, Y * Inner, 60000.0, Index++);   // Plane mesh is 1 m: scale = tile size in m
		const double Outer = Inner * 3.0;
		for (int32 X = -1; X <= 1; ++X)
			for (int32 Y = -1; Y <= 1; ++Y)
				if (X != 0 || Y != 0)
					AddTile(X * Outer, Y * Outer, 180000.0, Index++);
	}
	// Deep sea floor beyond the landscape so open water reads the same as around the island.
	UStaticMesh* SeabedPlane = SeabedMaterial ? LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane")) : nullptr;
	if (UStaticMesh* Plane = SeabedPlane)
	{
		AStaticMeshActor* Seabed = SpawnNamed<AStaticMeshActor>(World, TEXT("Seabed"), F, FVector(0, 0, -5200.0));
		UStaticMeshComponent* C = Seabed->GetStaticMeshComponent();
		C->SetStaticMesh(Plane);
		C->SetMaterial(0, SeabedMaterial);
		C->SetCastShadow(false);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Seabed->SetActorScale3D(FVector(4000.0, 4000.0, 1.0));
	}
	UE_LOG(LogBlyskuchIsland, Display, TEXT("Environment ready"));
}

void UBlyskuchIslandBuilder::SetupGameplay(FVector PlayerStart, FRotator PlayerStartRotation)
{
	UWorld* World = EdWorld();
	if (!World) return;
	AWorldSettings* WS = World->GetWorldSettings();
	WS->bForceNoPrecomputedLighting = true;
	if (UClass* GM = StaticLoadClass(AGameModeBase::StaticClass(), nullptr, TEXT("/Script/Blyskuch.BlyskuchIslandGameMode")))
	{
		WS->DefaultGameMode = GM;
	}
	WS->KillZ = -1000000.f;
	SpawnNamed<APlayerStart>(World, TEXT("PlayerStart"), TEXT("Island"), PlayerStart, PlayerStartRotation);
	WS->MarkPackageDirty();
}
