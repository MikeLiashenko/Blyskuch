#include "City/BlyskuchBuildings.h"

#include "Components/InstancedStaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "UObject/StrongObjectPtr.h"

DEFINE_LOG_CATEGORY_STATIC(LogBlyskuchCity, Log, All);

namespace BlyskuchCity
{
	/** A kit mesh with its local extent: facade plane at X = 0 (outside +X), span along Y, height along Z. */
	struct FPiece
	{
		UStaticMesh* Mesh = nullptr;
		FBox Box = FBox(ForceInit);
		TArray<FBlyskuchOpening> Openings;
		float MinY() const { return Box.Min.Y; }
		float MaxY() const { return Box.Max.Y; }
		float SpanY() const { return FMath::Max(1.f, Box.Max.Y - Box.Min.Y); }
		float Height() const { return FMath::Max(1.f, Box.Max.Z); }
	};

	struct FBand
	{
		FString Level;
		TArray<FPiece> Walls;
		TArray<FPiece> Entrances;
		FPiece Corner;
		float Height() const { return Walls.Num() ? Walls[0].Height() : 0.f; }
		float CornerSize() const { return Corner.Mesh ? FMath::Max(0.f, Corner.Box.Max.Y) : 0.f; }
	};

	struct FStyle
	{
		FString Name;
		TArray<FString> Use;
		TArray<FBand> Bottom;
		FBand Repeat;
		TArray<FBand> Top;
	};

	struct FLibrary
	{
		bool bLoaded = false;
		TArray<FStyle> Styles;
		TArray<TStrongObjectPtr<UObject>> Keep;
		TStrongObjectPtr<UStaticMesh> Cube;
		TStrongObjectPtr<UMaterialInterface> RoofMat;
		TMap<FString, TArray<FBlyskuchOpening>> OpeningsByPath;

		bool LoadPiece(const FString& Path, FPiece& Out)
		{
			if (Path.IsEmpty()) return false;
			UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *Path);
			if (!M)
			{
				UE_LOG(LogBlyskuchCity, Warning, TEXT("missing kit mesh %s"), *Path);
				return false;
			}
			Keep.Emplace(M);
			Out.Mesh = M;
			Out.Box = M->GetBoundingBox();
			if (const TArray<FBlyskuchOpening>* O = OpeningsByPath.Find(Path)) Out.Openings = *O;
			return true;
		}

		bool LoadBand(const TSharedPtr<FJsonObject>& J, FBand& Out)
		{
			if (!J.IsValid()) return false;
			Out.Level = J->GetStringField(TEXT("level"));
			for (const TSharedPtr<FJsonValue>& V : J->GetArrayField(TEXT("walls")))
			{
				FPiece P;
				if (LoadPiece(V->AsString(), P)) Out.Walls.Add(P);
			}
			for (const TSharedPtr<FJsonValue>& V : J->GetArrayField(TEXT("entrances")))
			{
				FPiece P;
				if (LoadPiece(V->AsString(), P)) Out.Entrances.Add(P);
			}
			LoadPiece(J->GetStringField(TEXT("corner")), Out.Corner);
			return Out.Walls.Num() > 0;
		}

		void Load()
		{
			if (bLoaded) return;
			bLoaded = true;
			Cube.Reset(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube")));
			RoofMat.Reset(LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/World/Materials/MI_Shoulder.MI_Shoulder")));
			{
				FString OT;
				TSharedPtr<FJsonObject> OJ;
				if (FFileHelper::LoadFileToString(OT, *(FPaths::ProjectContentDir() / TEXT("WorldData/KitOpenings.json"))) &&
					FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(OT), OJ) && OJ.IsValid())
				{
					for (const TPair<FString, TSharedPtr<FJsonValue>>& KV : OJ->Values)
					{
						TArray<FBlyskuchOpening>& Arr = OpeningsByPath.FindOrAdd(KV.Key);
						for (const TSharedPtr<FJsonValue>& R : KV.Value->AsObject()->GetArrayField(TEXT("o")))
						{
							const TArray<TSharedPtr<FJsonValue>>& V = R->AsArray();
							if (V.Num() < 5) continue;
							Arr.Add({ float(V[0]->AsNumber()), float(V[1]->AsNumber()), float(V[2]->AsNumber()), float(V[3]->AsNumber()), float(V[4]->AsNumber()) });
						}
					}
				}
			}
			FString Text;
			const FString File = FPaths::ProjectContentDir() / TEXT("WorldData/BuildingKits.json");
			if (!FFileHelper::LoadFileToString(Text, *File))
			{
				UE_LOG(LogBlyskuchCity, Error, TEXT("cannot read %s"), *File);
				return;
			}
			TSharedPtr<FJsonObject> Root;
			if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root.IsValid()) return;
			for (const TSharedPtr<FJsonValue>& SV : Root->GetArrayField(TEXT("styles")))
			{
				const TSharedPtr<FJsonObject> S = SV->AsObject();
				FStyle St;
				St.Name = S->GetStringField(TEXT("name"));
				for (const TSharedPtr<FJsonValue>& U : S->GetArrayField(TEXT("use"))) St.Use.Add(U->AsString());
				for (const TSharedPtr<FJsonValue>& B : S->GetArrayField(TEXT("bottom")))
				{
					FBand Band;
					if (LoadBand(B->AsObject(), Band)) St.Bottom.Add(MoveTemp(Band));
				}
				for (const TSharedPtr<FJsonValue>& B : S->GetArrayField(TEXT("top")))
				{
					FBand Band;
					if (LoadBand(B->AsObject(), Band)) St.Top.Add(MoveTemp(Band));
				}
				if (LoadBand(S->GetObjectField(TEXT("repeat")), St.Repeat) && St.Bottom.Num() > 0)
				{
					Styles.Add(MoveTemp(St));
				}
			}
			UE_LOG(LogBlyskuchCity, Display, TEXT("building kits: %d styles, %d meshes"), Styles.Num(), Keep.Num());
		}

		const FStyle* Pick(const FString& StyleName, const FString& Kind, int32 Seed) const
		{
			if (!StyleName.IsEmpty())
			{
				for (const FStyle& S : Styles) if (S.Name == StyleName) return &S;
			}
			TArray<const FStyle*> C;
			for (const FStyle& S : Styles) if (S.Use.Contains(Kind)) C.Add(&S);
			if (C.Num() == 0) for (const FStyle& S : Styles) C.Add(&S);
			return C.Num() ? C[FMath::Abs(Seed) % C.Num()] : nullptr;
		}
	};

	FLibrary& Lib()
	{
		static FLibrary L;
		L.Load();
		return L;
	}

	/** Bands from the ground up for a building of about Height cm. */
	void BuildSequence(const FStyle& Style, float Height, TArray<const FBand*>& Seq)
	{
		const FStyle* S = &Style;
		float HB = 0.f, HT = 0.f;
		for (const FBand& B : S->Bottom) HB += B.Height();
		for (const FBand& B : S->Top) HT += B.Height();
		const float HR = FMath::Max(50.f, S->Repeat.Height());
		if (HB + HT + HR <= Height * 1.25f)
		{
			for (const FBand& B : S->Bottom) Seq.Add(&B);
			const int32 K = FMath::Max(0, FMath::RoundToInt((Height - HB - HT) / HR));
			for (int32 i = 0; i < K; ++i) Seq.Add(&S->Repeat);
			for (const FBand& B : S->Top) Seq.Add(&B);
		}
		else
		{
			// low building: ground band, as many typical bands as fit, one cornice band
			Seq.Add(&S->Bottom[0]);
			const float HC = S->Top.Num() ? S->Top[0].Height() : 0.f;
			const int32 K = FMath::Max(0, FMath::RoundToInt((Height - S->Bottom[0].Height() - HC) / HR));
			for (int32 i = 0; i < K; ++i) Seq.Add(&S->Repeat);
			if (S->Top.Num()) Seq.Add(&S->Top[0]);
		}
	}
}

ABlyskuchBuildingCluster::ABlyskuchBuildingCluster()
{
	PrimaryActorTick.bCanEverTick = false;
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	Root->SetMobility(EComponentMobility::Static);
	RootComponent = Root;
}

TArray<FString> ABlyskuchBuildingCluster::GetStyleNames()
{
	TArray<FString> Out;
	for (const BlyskuchCity::FStyle& S : BlyskuchCity::Lib().Styles) Out.Add(S.Name);
	return Out;
}

void ABlyskuchBuildingCluster::ClearBuildings()
{
	for (auto& KV : Pools)
	{
		if (KV.Value) KV.Value->DestroyComponent();
	}
	Pools.Reset();
	if (Roofs)
	{
		Roofs->DestroyComponent();
		Roofs = nullptr;
	}
}

UInstancedStaticMeshComponent* ABlyskuchBuildingCluster::PoolFor(UStaticMesh* Mesh, UMaterialInterface* Mat)
{
	TObjectPtr<UInstancedStaticMeshComponent>* Found = Pools.Find(Mesh);
	if (Found && *Found) return Found->Get();
	UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this);
	C->SetStaticMesh(Mesh);
	if (Mat) C->SetMaterial(0, Mat);
	C->SetMobility(EComponentMobility::Static);
	C->SetupAttachment(Root);
	C->RegisterComponent();
	AddInstanceComponent(C);
	Pools.Add(Mesh, C);
	return C;
}

void ABlyskuchBuildingCluster::AddPiece(UStaticMesh* Mesh, const FTransform& T)
{
	if (Mesh) Pending.FindOrAdd(Mesh).Add(T.GetRelativeTransform(GetActorTransform()));
}

void ABlyskuchBuildingCluster::AddRoof(const FTransform& T)
{
	Pending.FindOrAdd(nullptr).Add(T.GetRelativeTransform(GetActorTransform()));
}

void ABlyskuchBuildingCluster::Flush()
{
	BlyskuchCity::FLibrary& L = BlyskuchCity::Lib();
	for (TPair<UStaticMesh*, TArray<FTransform>>& KV : Pending)
	{
		if (KV.Value.Num() == 0) continue;
		UInstancedStaticMeshComponent* C = nullptr;
		if (KV.Key)
		{
			C = PoolFor(KV.Key, nullptr);
		}
		else if (L.Cube.IsValid())
		{
			if (!Roofs)
			{
				Roofs = NewObject<UInstancedStaticMeshComponent>(this);
				Roofs->SetStaticMesh(L.Cube.Get());
				if (L.RoofMat.IsValid()) Roofs->SetMaterial(0, L.RoofMat.Get());
				Roofs->SetMobility(EComponentMobility::Static);
				Roofs->SetupAttachment(Root);
				Roofs->RegisterComponent();
				AddInstanceComponent(Roofs);
			}
			C = Roofs;
		}
		if (C) C->AddInstances(KV.Value, false, false, false);
	}
	Pending.Reset();
}

int32 ABlyskuchBuildingCluster::AddBuilding(const FBlyskuchBuildingSpec& Spec)
{
	const int32 N = Assemble(Spec);
	Flush();
	return N;
}

int32 ABlyskuchBuildingCluster::AddBuildings(const TArray<FBlyskuchBuildingSpec>& Specs)
{
	int32 N = 0;
	for (const FBlyskuchBuildingSpec& S : Specs) N += Assemble(S);
	Flush();
	return N;
}

float ABlyskuchBuildingCluster::ForEachPiece(const FBlyskuchBuildingSpec& Spec, TFunctionRef<void(const FBlyskuchPlacedPiece&)> Fn, float* OutLastBandHeight)
{
	using namespace BlyskuchCity;
	FLibrary& L = Lib();
	const FStyle* S = L.Pick(Spec.Style, Spec.Kind, Spec.Seed);
	if (!S) return 0.f;
	FRandomStream Rng(Spec.Seed);

	TArray<const FBand*> Seq;
	BuildSequence(*S, Spec.Height, Seq);

	// ---- footprint in building space: X = front normal, Y = left along the street
	const FRotator BaseRot(0.f, Spec.Yaw, 0.f);
	const FVector Fwd = BaseRot.Vector();
	const FVector Left = FRotationMatrix(BaseRot).GetUnitAxis(EAxis::Y);
	const float HX = Spec.Depth * 0.5f, HY = Spec.Width * 0.5f;

	int32 BandIndex = 0;
	auto Emit = [&](const FPiece& P, const FTransform& T, bool bCornerPiece)
	{
		FBlyskuchPlacedPiece PP;
		PP.Mesh = P.Mesh;
		PP.Xf = T;
		PP.Box = P.Box;
		PP.bCorner = bCornerPiece;
		PP.Band = BandIndex;
		PP.Openings = &P.Openings;
		Fn(PP);
	};
	float Z = Spec.Center.Z;
	for (int32 BI = 0; BI < Seq.Num(); ++BI)
	{
		const FBand& B = *Seq[BI];
		BandIndex = BI;
		const FPiece& Wall = B.Walls[Rng.RandRange(0, B.Walls.Num() - 1)];
		const FPiece* Alt = B.Walls.Num() > 1 ? &B.Walls[Rng.RandRange(0, B.Walls.Num() - 1)] : nullptr;
		const float C = B.CornerSize();
		for (int32 Side = 0; Side < 4; ++Side)
		{
			const float A = Spec.Yaw + 90.f * Side;
			const FRotator Rot(0.f, A, 0.f);
			const FVector N = Rot.Vector();
			const FVector T = FRotationMatrix(Rot).GetUnitAxis(EAxis::Y);
			const bool bAlongWidth = (Side % 2) == 0;
			const float Dist = bAlongWidth ? HX : HY;
			const float Len = bAlongWidth ? 2.f * HY : 2.f * HX;
			const FVector Start = Spec.Center + N * Dist - T * (Len * 0.5f);
			auto At = [&](float S0) { return FVector(Start.X, Start.Y, Z) + T * S0; };

			const bool bCorner = B.Corner.Mesh && Len > 2.f * C + 50.f;
			if (bCorner)
			{
				Emit(B.Corner, FTransform(Rot, At(0.f)), true);
			}
			const float S0 = bCorner ? C : 0.f;
			const float S1 = Len - (bCorner ? C : 0.f);

			// run of walls between s0 and s1, scaled along the facade to fit exactly
			auto Run = [&](float R0, float R1)
			{
				const float RL = R1 - R0;
				if (RL < 20.f) return;
				const int32 Count = FMath::Max(1, FMath::RoundToInt(RL / Wall.SpanY()));
				const float Seg = RL / Count;
				for (int32 i = 0; i < Count; ++i)
				{
					const FPiece& P = (Alt && Rng.FRand() < 0.25f) ? *Alt : Wall;
					const float Sy = Seg / P.SpanY();
					const float End = R0 + Seg * (i + 1);
					const FVector Pos = At(End - P.MaxY() * Sy);
					Emit(P, FTransform(Rot, Pos, FVector(1.f, Sy, 1.f)), false);
				}
			};

			// street entrance in the middle of the front ground band
			const bool bEntrance = Side == 0 && BI == 0 && B.Entrances.Num() > 0;
			if (bEntrance)
			{
				const FPiece& E = B.Entrances[Rng.RandRange(0, B.Entrances.Num() - 1)];
				const float EW = E.SpanY();
				if (S1 - S0 > EW + 200.f)
				{
					const float Mid = (S0 + S1) * 0.5f;
					const float E0 = Mid - EW * 0.5f, E1 = Mid + EW * 0.5f;
					Run(S0, E0);
					Emit(E, FTransform(Rot, At(E1 - E.MaxY())), false);
					Run(E1, S1);
					continue;
				}
			}
			Run(S0, S1);
		}
		Z += B.Height();
	}

	if (OutLastBandHeight) *OutLastBandHeight = Seq.Num() ? Seq.Last()->Height() : 0.f;
	return Z - Spec.Center.Z;
}

int32 ABlyskuchBuildingCluster::Assemble(const FBlyskuchBuildingSpec& Spec)
{
	int32 Placed = 0;
	float LastBand = 0.f;
	const float H = ForEachPiece(Spec, [&](const FBlyskuchPlacedPiece& P)
	{
		AddPiece(P.Mesh, P.Xf);
		++Placed;
	}, &LastBand);
	if (Placed == 0) return 0;
	const float Z = Spec.Center.Z + H;
	const FRotator BaseRot(0.f, Spec.Yaw, 0.f);
	// flat gravel roof just under the top of the last band (the parapet / cornice stays visible)
	const float RoofZ = Z - FMath::Min(60.f, LastBand * 0.5f);
	const FVector RC = FVector(Spec.Center.X, Spec.Center.Y, RoofZ - 15.f);
	AddRoof(FTransform(BaseRot, RC, FVector((Spec.Depth - 40.f) / 100.f, (Spec.Width - 40.f) / 100.f, 0.3f)));
	LastHeight = H;
	return Placed;
}

float ABlyskuchBuildingCluster::ResolveHeight(const FBlyskuchBuildingSpec& Spec)
{
	using namespace BlyskuchCity;
	const FStyle* S = Lib().Pick(Spec.Style, Spec.Kind, Spec.Seed);
	if (!S) return Spec.Height;
	TArray<const FBand*> Seq;
	BuildSequence(*S, Spec.Height, Seq);
	float H = 0.f;
	for (const FBand* B : Seq) H += B->Height();
	return H;
}

void ABlyskuchBuildingCluster::ResolveBands(const FBlyskuchBuildingSpec& Spec, TArray<float>& OutHeights, int32& OutTopBands)
{
	using namespace BlyskuchCity;
	OutHeights.Reset();
	OutTopBands = 0;
	const FStyle* S = Lib().Pick(Spec.Style, Spec.Kind, Spec.Seed);
	if (!S) return;
	TArray<const FBand*> Seq;
	BuildSequence(*S, Spec.Height, Seq);
	for (const FBand* B : Seq)
	{
		OutHeights.Add(B->Height());
		bool bTop = false;
		for (const FBand& T : S->Top) bTop |= (&T == B);
		if (bTop) ++OutTopBands;
	}
}
