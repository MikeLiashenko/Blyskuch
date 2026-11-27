#pragma once

#include "CoreMinimal.h"

/** One road graph node (Content/WorldData/Roads.bin, written by Tools/world/gen_roadgraph.py). */
struct FBlyskuchRoadNode
{
	FVector3f P;      // m, world
	uint8 Width;      // road width, m
	uint8 Sidewalk;   // sidewalk width, dm (0 = none)
	uint8 Type;       // 0 street, 1 arterial, 2 rural, 3 highway
	uint8 Flags;      // 1 town, 2 bridge, 4 tunnel
};
static_assert(sizeof(FBlyskuchRoadNode) == 16, "Roads.bin node record is 16 bytes");

/**
 * The island's road network as a graph (~20 m between nodes): nearest-node queries on a grid, A* routes for the
 * navigator, chains of nodes for drawing the minimap and sidewalk paths for the pedestrians.
 */
class BLYSKUCH_API FBlyskuchRoadGraph
{
public:
	enum : uint8 { FlagTown = 1, FlagBridge = 2, FlagTunnel = 4 };

	/** Loaded on first use. */
	static const FBlyskuchRoadGraph& Get();

	bool IsLoaded() const { return Nodes.Num() > 0; }
	int32 Num() const { return Nodes.Num(); }
	const FBlyskuchRoadNode& Node(int32 i) const { return Nodes[i]; }
	/** node position, cm */
	FVector Pos(int32 i) const { return FVector(Nodes[i].P) * 100.0; }
	TConstArrayView<int32> Links(int32 i) const { return TConstArrayView<int32>(Adj.GetData() + AdjFirst[i], AdjFirst[i + 1] - AdjFirst[i]); }

	/** nearest node within MaxDist (cm, 2D); Filter 0 any, 1 town nodes with a sidewalk, 2 drivable (not a footpath) */
	int32 FindNearest(const FVector& P, double MaxDist = 50000.0, int32 Filter = 0) const;
	/** node indices within Radius (cm, 2D) */
	void Query(const FVector2D& Center, double Radius, TArray<int32>& Out) const;
	/** A* on edge length; false if not connected */
	bool FindPath(int32 From, int32 To, TArray<int32>& OutNodes) const;

	/** polylines of degree-2 nodes between junctions / ends, for drawing */
	struct FChain
	{
		TArray<int32> Nodes;
		FBox2D Bounds;   // cm
		uint8 Type = 0;
		uint8 Flags = 0;
	};
	const TArray<FChain>& GetChains() const { return Chains; }
	/** chains whose bounds intersect the box (cm) */
	void QueryChains(const FBox2D& Box, TArray<int32>& Out) const;

private:
	FBlyskuchRoadGraph();
	void Load();
	void BuildChains();
	FIntPoint CellOf(double Xcm, double Ycm) const;

	TArray<FBlyskuchRoadNode> Nodes;
	TArray<int32> AdjFirst;
	TArray<int32> Adj;

	// uniform grid of node indices
	static constexpr double CellCm = 25000.0;
	static constexpr double OriginCm = -4000000.0;
	static constexpr int32 GridN = 320;
	TArray<int32> CellFirst;
	TArray<int32> CellNodes;

	TArray<FChain> Chains;
	// coarse grid of chain indices (2 km cells)
	static constexpr double ChainCellCm = 200000.0;
	static constexpr int32 ChainGridN = 40;
	TArray<TArray<int32>> ChainCells;
};
