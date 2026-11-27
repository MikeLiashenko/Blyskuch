#include "World/BlyskuchRoadGraph.h"

#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Algo/Reverse.h"

DEFINE_LOG_CATEGORY_STATIC(LogBlyskuchRoads, Log, All);

const FBlyskuchRoadGraph& FBlyskuchRoadGraph::Get()
{
	static FBlyskuchRoadGraph Graph;
	return Graph;
}

FBlyskuchRoadGraph::FBlyskuchRoadGraph()
{
	Load();
}

FIntPoint FBlyskuchRoadGraph::CellOf(double Xcm, double Ycm) const
{
	return FIntPoint(FMath::Clamp(int32((Xcm - OriginCm) / CellCm), 0, GridN - 1), FMath::Clamp(int32((Ycm - OriginCm) / CellCm), 0, GridN - 1));
}

void FBlyskuchRoadGraph::Load()
{
	TArray<uint8> Data;
	const FString File = FPaths::ProjectContentDir() / TEXT("WorldData/Roads.bin");
	if (!FFileHelper::LoadFileToArray(Data, *File) || Data.Num() < 16 || FMemory::Memcmp(Data.GetData(), "BRDG", 4) != 0)
	{
		UE_LOG(LogBlyskuchRoads, Warning, TEXT("no road graph (%s)"), *File);
		return;
	}
	uint32 Head[3];
	FMemory::Memcpy(Head, Data.GetData() + 4, 12);
	const int64 NN = Head[1], NE = Head[2];
	if (Head[0] != 1 || Data.Num() < 16 + NN * 16 + NE * 8)
	{
		UE_LOG(LogBlyskuchRoads, Warning, TEXT("bad road graph"));
		return;
	}
	Nodes.SetNumUninitialized(NN);
	FMemory::Memcpy(Nodes.GetData(), Data.GetData() + 16, NN * 16);
	const uint32* E = reinterpret_cast<const uint32*>(Data.GetData() + 16 + NN * 16);

	// adjacency (CSR)
	TArray<int32> Deg;
	Deg.SetNumZeroed(NN);
	for (int64 i = 0; i < NE; ++i)
	{
		if (E[i * 2] < NN && E[i * 2 + 1] < NN)
		{
			++Deg[E[i * 2]];
			++Deg[E[i * 2 + 1]];
		}
	}
	AdjFirst.SetNumUninitialized(NN + 1);
	AdjFirst[0] = 0;
	for (int64 i = 0; i < NN; ++i) AdjFirst[i + 1] = AdjFirst[i] + Deg[i];
	Adj.SetNumUninitialized(AdjFirst[NN]);
	TArray<int32> Fill = AdjFirst;
	for (int64 i = 0; i < NE; ++i)
	{
		const uint32 A = E[i * 2], B = E[i * 2 + 1];
		if (A < NN && B < NN)
		{
			Adj[Fill[A]++] = B;
			Adj[Fill[B]++] = A;
		}
	}

	// grid
	const int32 NC = GridN * GridN;
	TArray<int32> Count;
	Count.SetNumZeroed(NC);
	for (int64 i = 0; i < NN; ++i)
	{
		const FIntPoint C = CellOf(Nodes[i].P.X * 100.0, Nodes[i].P.Y * 100.0);
		++Count[C.Y * GridN + C.X];
	}
	CellFirst.SetNumUninitialized(NC + 1);
	CellFirst[0] = 0;
	for (int32 c = 0; c < NC; ++c) CellFirst[c + 1] = CellFirst[c] + Count[c];
	CellNodes.SetNumUninitialized(NN);
	TArray<int32> CF = CellFirst;
	for (int64 i = 0; i < NN; ++i)
	{
		const FIntPoint C = CellOf(Nodes[i].P.X * 100.0, Nodes[i].P.Y * 100.0);
		CellNodes[CF[C.Y * GridN + C.X]++] = int32(i);
	}
	BuildChains();
	UE_LOG(LogBlyskuchRoads, Display, TEXT("road graph: %lld nodes, %lld edges, %d chains"), NN, NE, Chains.Num());
}

void FBlyskuchRoadGraph::BuildChains()
{
	// walk every edge once; a chain runs between nodes whose degree is not 2
	const int32 NN = Nodes.Num();
	TSet<uint64> Used;
	auto Key = [](int32 A, int32 B) { return (uint64(FMath::Min(A, B)) << 32) | uint64(FMath::Max(A, B)); };
	auto Deg = [this](int32 i) { return AdjFirst[i + 1] - AdjFirst[i]; };
	auto Walk = [&](int32 Start, int32 Next)
	{
		FChain C;
		C.Nodes.Add(Start);
		int32 Prev = Start, Cur = Next;
		Used.Add(Key(Prev, Cur));
		while (true)
		{
			C.Nodes.Add(Cur);
			if (Deg(Cur) != 2 || Cur == Start) break;
			const TConstArrayView<int32> L = Links(Cur);
			const int32 N = L[0] == Prev ? L[1] : L[0];
			if (Used.Contains(Key(Cur, N))) break;
			Used.Add(Key(Cur, N));
			Prev = Cur;
			Cur = N;
		}
		C.Bounds = FBox2D(ForceInit);
		int32 Hw = 0;
		for (int32 n : C.Nodes)
		{
			C.Bounds += FVector2D(Nodes[n].P.X * 100.0, Nodes[n].P.Y * 100.0);
			Hw = FMath::Max<int32>(Hw, Nodes[n].Type);
			C.Flags |= Nodes[n].Flags;
		}
		C.Type = uint8(Hw);
		Chains.Add(MoveTemp(C));
	};
	for (int32 i = 0; i < NN; ++i)
	{
		if (Deg(i) == 2) continue;
		for (int32 n : Links(i))
		{
			if (!Used.Contains(Key(i, n))) Walk(i, n);
		}
	}
	// pure loops
	for (int32 i = 0; i < NN; ++i)
	{
		for (int32 n : Links(i))
		{
			if (!Used.Contains(Key(i, n))) Walk(i, n);
		}
	}
	ChainCells.SetNum(ChainGridN * ChainGridN);
	for (int32 c = 0; c < Chains.Num(); ++c)
	{
		const FBox2D& B = Chains[c].Bounds;
		const int32 X0 = FMath::Clamp(int32((B.Min.X - OriginCm) / ChainCellCm), 0, ChainGridN - 1);
		const int32 X1 = FMath::Clamp(int32((B.Max.X - OriginCm) / ChainCellCm), 0, ChainGridN - 1);
		const int32 Y0 = FMath::Clamp(int32((B.Min.Y - OriginCm) / ChainCellCm), 0, ChainGridN - 1);
		const int32 Y1 = FMath::Clamp(int32((B.Max.Y - OriginCm) / ChainCellCm), 0, ChainGridN - 1);
		for (int32 y = Y0; y <= Y1; ++y)
			for (int32 x = X0; x <= X1; ++x)
				ChainCells[y * ChainGridN + x].Add(c);
	}
}

void FBlyskuchRoadGraph::QueryChains(const FBox2D& Box, TArray<int32>& Out) const
{
	Out.Reset();
	if (Chains.Num() == 0) return;
	const int32 X0 = FMath::Clamp(int32((Box.Min.X - OriginCm) / ChainCellCm), 0, ChainGridN - 1);
	const int32 X1 = FMath::Clamp(int32((Box.Max.X - OriginCm) / ChainCellCm), 0, ChainGridN - 1);
	const int32 Y0 = FMath::Clamp(int32((Box.Min.Y - OriginCm) / ChainCellCm), 0, ChainGridN - 1);
	const int32 Y1 = FMath::Clamp(int32((Box.Max.Y - OriginCm) / ChainCellCm), 0, ChainGridN - 1);
	TSet<int32> Seen;
	for (int32 y = Y0; y <= Y1; ++y)
	{
		for (int32 x = X0; x <= X1; ++x)
		{
			for (int32 c : ChainCells[y * ChainGridN + x])
			{
				if (Chains[c].Bounds.Intersect(Box) && !Seen.Contains(c))
				{
					Seen.Add(c);
					Out.Add(c);
				}
			}
		}
	}
}

void FBlyskuchRoadGraph::Query(const FVector2D& Center, double Radius, TArray<int32>& Out) const
{
	Out.Reset();
	if (!IsLoaded()) return;
	const FIntPoint A = CellOf(Center.X - Radius, Center.Y - Radius);
	const FIntPoint B = CellOf(Center.X + Radius, Center.Y + Radius);
	const double R2 = Radius * Radius;
	for (int32 y = A.Y; y <= B.Y; ++y)
	{
		for (int32 x = A.X; x <= B.X; ++x)
		{
			const int32 c = y * GridN + x;
			for (int32 k = CellFirst[c]; k < CellFirst[c + 1]; ++k)
			{
				const int32 n = CellNodes[k];
				const double dx = Nodes[n].P.X * 100.0 - Center.X, dy = Nodes[n].P.Y * 100.0 - Center.Y;
				if (dx * dx + dy * dy <= R2) Out.Add(n);
			}
		}
	}
}

int32 FBlyskuchRoadGraph::FindNearest(const FVector& P, double MaxDist, int32 Filter) const
{
	if (!IsLoaded()) return INDEX_NONE;
	// grow the search ring until something is found
	for (double R = FMath::Min(MaxDist, 30000.0); ; R = FMath::Min(R * 3.0, MaxDist))
	{
		TArray<int32> Cand;
		Query(FVector2D(P), R, Cand);
		int32 Best = INDEX_NONE;
		double BestD = TNumericLimits<double>::Max();
		for (int32 n : Cand)
		{
			const FBlyskuchRoadNode& N = Nodes[n];
			if (Filter == 1 && (!(N.Flags & FlagTown) || N.Sidewalk == 0 || (N.Flags & (FlagBridge | FlagTunnel)))) continue;
			if (Filter == 2 && AdjFirst[n + 1] == AdjFirst[n]) continue;
			const double D = FVector::DistSquared(FVector(N.P) * 100.0, P) + 0.0;
			if (D < BestD)
			{
				BestD = D;
				Best = n;
			}
		}
		if (Best != INDEX_NONE || R >= MaxDist) return Best;
	}
}

bool FBlyskuchRoadGraph::FindPath(int32 From, int32 To, TArray<int32>& OutNodes) const
{
	OutNodes.Reset();
	if (!Nodes.IsValidIndex(From) || !Nodes.IsValidIndex(To)) return false;
	if (From == To)
	{
		OutNodes.Add(From);
		return true;
	}
	const int32 NN = Nodes.Num();
	TArray<float> G;
	G.Init(TNumericLimits<float>::Max(), NN);
	TArray<int32> Parent;
	Parent.Init(INDEX_NONE, NN);
	TBitArray<> Closed(false, NN);
	struct FOpen
	{
		float F;
		int32 N;
		bool operator<(const FOpen& O) const { return F < O.F; }
	};
	TArray<FOpen> Heap;
	const FVector3f Goal = Nodes[To].P;
	// prefer bigger roads a little (they read better as a route and are faster)
	auto Cost = [this](int32 A, int32 B)
	{
		const float L = FVector3f::Dist(Nodes[A].P, Nodes[B].P);
		const uint8 T = FMath::Max(Nodes[A].Type, Nodes[B].Type);
		return L * (T == 3 ? 0.7f : T == 1 ? 0.85f : T == 2 ? 0.9f : 1.f);
	};
	G[From] = 0.f;
	Heap.HeapPush({ FVector3f::Dist(Nodes[From].P, Goal) * 0.7f, From });
	int32 Expanded = 0;
	while (Heap.Num() > 0)
	{
		FOpen O;
		Heap.HeapPop(O, EAllowShrinking::No);
		if (Closed[O.N]) continue;
		Closed[O.N] = true;
		if (O.N == To) break;
		if (++Expanded > 400000) break;
		for (int32 n : Links(O.N))
		{
			if (Closed[n]) continue;
			const float NG = G[O.N] + Cost(O.N, n);
			if (NG < G[n])
			{
				G[n] = NG;
				Parent[n] = O.N;
				Heap.HeapPush({ NG + FVector3f::Dist(Nodes[n].P, Goal) * 0.7f, n });
			}
		}
	}
	if (Parent[To] == INDEX_NONE) return false;
	for (int32 n = To; n != INDEX_NONE; n = Parent[n])
	{
		OutNodes.Add(n);
		if (n == From) break;
	}
	Algo::Reverse(OutNodes);
	return OutNodes.Num() > 0 && OutNodes[0] == From;
}
