#include "Character/BlyskuchRagdoll.h"

#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "PhysicsEngine/BodySetup.h"
#include "PhysicsEngine/PhysicsAsset.h"
#include "PhysicsEngine/PhysicsConstraintTemplate.h"
#include "PhysicsEngine/SkeletalBodySetup.h"
#include "UObject/Package.h"

DEFINE_LOG_CATEGORY_STATIC(LogBlyskuchRagdoll, Log, All);

namespace
{
	struct FBodySpec
	{
		const TCHAR* Bone;
		const TCHAR* Tip;       // the capsule runs from the bone to this bone (nullptr: Length along the bone's own X)
		float Radius;           // cm
		float Length;           // cm, only without a tip
		const TCHAR* Parent;    // body this one hangs from (nullptr: root body)
		float Swing;            // joint cone, deg
		float Twist;
	};

	// Bip01 (Rocketbox / 3ds Max biped) names
	const FBodySpec Specs[] = {
		{ TEXT("Bip01 Pelvis"), TEXT("Bip01 Spine1"), 13.f, 0.f, nullptr, 0.f, 0.f },
		{ TEXT("Bip01 Spine1"), TEXT("Bip01 Neck"), 14.f, 0.f, TEXT("Bip01 Pelvis"), 25.f, 20.f },
		{ TEXT("Bip01 Head"), nullptr, 10.f, 14.f, TEXT("Bip01 Spine1"), 35.f, 40.f },
		{ TEXT("Bip01 L UpperArm"), TEXT("Bip01 L Forearm"), 6.5f, 0.f, TEXT("Bip01 Spine1"), 75.f, 45.f },
		{ TEXT("Bip01 R UpperArm"), TEXT("Bip01 R Forearm"), 6.5f, 0.f, TEXT("Bip01 Spine1"), 75.f, 45.f },
		{ TEXT("Bip01 L Forearm"), TEXT("Bip01 L Hand"), 5.f, 0.f, TEXT("Bip01 L UpperArm"), 70.f, 20.f },
		{ TEXT("Bip01 R Forearm"), TEXT("Bip01 R Hand"), 5.f, 0.f, TEXT("Bip01 R UpperArm"), 70.f, 20.f },
		{ TEXT("Bip01 L Thigh"), TEXT("Bip01 L Calf"), 9.f, 0.f, TEXT("Bip01 Pelvis"), 50.f, 20.f },
		{ TEXT("Bip01 R Thigh"), TEXT("Bip01 R Calf"), 9.f, 0.f, TEXT("Bip01 Pelvis"), 50.f, 20.f },
		{ TEXT("Bip01 L Calf"), TEXT("Bip01 L Foot"), 7.f, 0.f, TEXT("Bip01 L Thigh"), 60.f, 10.f },
		{ TEXT("Bip01 R Calf"), TEXT("Bip01 R Foot"), 7.f, 0.f, TEXT("Bip01 R Thigh"), 60.f, 10.f },
	};

	TMap<TWeakObjectPtr<USkeletalMesh>, TObjectPtr<UPhysicsAsset>>& Cache()
	{
		static TMap<TWeakObjectPtr<USkeletalMesh>, TObjectPtr<UPhysicsAsset>> C;
		return C;
	}

	// the importer may have turned the spaces of the 3ds Max names into underscores or dashes
	int32 FindBone(const FReferenceSkeleton& RS, const TCHAR* Name, FName& OutName)
	{
		for (const TCHAR* Sep : { TEXT(" "), TEXT("_"), TEXT("-"), TEXT("") })
		{
			const FName N(*FString(Name).Replace(TEXT(" "), Sep));
			const int32 I = RS.FindBoneIndex(N);
			if (I != INDEX_NONE) { OutName = N; return I; }
		}
		return INDEX_NONE;
	}

	UPhysicsAsset* Build(USkeletalMesh* Mesh)
	{
		const FReferenceSkeleton& RS = Mesh->GetRefSkeleton();
		const int32 Num = RS.GetNum();
		TArray<FTransform> CS;
		CS.SetNum(Num);
		for (int32 i = 0; i < Num; ++i)
		{
			const int32 P = RS.GetParentIndex(i);
			CS[i] = P == INDEX_NONE ? RS.GetRefBonePose()[i] : RS.GetRefBonePose()[i] * CS[P];
		}
		UPhysicsAsset* PA = NewObject<UPhysicsAsset>(GetTransientPackage(), NAME_None, RF_Transient);
		TSet<FName> Made;
		TMap<FName, FName> Real;   // spec name -> the bone's name in this skeleton
		for (const FBodySpec& S : Specs)
		{
			FName BoneName, TipName;
			const int32 B = FindBone(RS, S.Bone, BoneName);
			if (B == INDEX_NONE) continue;
			// sizes in the bone's own space: the Rocketbox bones carry a scale (the body is scaled with the bone in the sim)
			const float Sc = FMath::Max(CS[B].GetMaximumAxisScale(), 1e-4f);
			FVector Axis = FVector(S.Length / Sc, 0.f, 0.f);
			if (S.Tip)
			{
				const int32 T = FindBone(RS, S.Tip, TipName);
				if (T == INDEX_NONE) continue;
				Axis = CS[T].GetRelativeTransform(CS[B]).GetLocation();
			}
			const float Len = Axis.Size();
			if (Len * Sc < 1.f) continue;
			const float Rad = S.Radius / Sc;
			USkeletalBodySetup* BS = NewObject<USkeletalBodySetup>(PA, NAME_None, RF_Transient);
			BS->BoneName = BoneName;
			BS->PhysicsType = PhysType_Default;
			BS->CollisionTraceFlag = CTF_UseSimpleAsComplex;
			BS->bNeverNeedsCookedCollisionData = true;
			FKSphylElem E(Rad, FMath::Max(Len - 2.f * Rad, 1.f / Sc));
			E.Center = Axis * 0.5f;
			E.Rotation = FRotationMatrix::MakeFromZ(Axis / Len).Rotator();
			BS->AggGeom.SphylElems.Add(E);
			BS->CreatePhysicsMeshes();
			PA->SkeletalBodySetups.Add(BS);
			Made.Add(S.Bone);
			Real.Add(S.Bone, BoneName);
		}
		{
			FName PN;
			const int32 PB = FindBone(RS, TEXT("Bip01 Pelvis"), PN);
			UE_LOG(LogBlyskuchRagdoll, Display, TEXT("ragdoll %s: pelvis scale %.4f"), *Mesh->GetName(), PB != INDEX_NONE ? CS[PB].GetMaximumAxisScale() : -1.f);
		}
		if (!Made.Contains(TEXT("Bip01 Pelvis")) || Made.Num() < 6)
		{
			FString All;
			for (int32 i = 0; i < FMath::Min(Num, 40); ++i) All += TEXT("|") + RS.GetBoneName(i).ToString();
			UE_LOG(LogBlyskuchRagdoll, Warning, TEXT("ragdoll: %s has no Bip01 skeleton (%d bodies), bones: %s"), *Mesh->GetName(), Made.Num(), *All);
			return nullptr;
		}
		for (const FBodySpec& S : Specs)
		{
			if (!S.Parent || !Made.Contains(S.Bone) || !Made.Contains(S.Parent)) continue;
			const FName CB = Real[S.Bone], PB = Real[S.Parent];
			const int32 C = RS.FindBoneIndex(CB);
			const int32 P = RS.FindBoneIndex(PB);
			UPhysicsConstraintTemplate* T = NewObject<UPhysicsConstraintTemplate>(PA, NAME_None, RF_Transient);
			FConstraintInstance& CI = T->DefaultInstance;
			CI.ConstraintBone1 = CB;
			CI.ConstraintBone2 = PB;
			CI.SetRefFrame(EConstraintFrame::Frame1, FTransform::Identity);
			CI.SetRefFrame(EConstraintFrame::Frame2, CS[C].GetRelativeTransform(CS[P]));
			CI.SetLinearXMotion(LCM_Locked);
			CI.SetLinearYMotion(LCM_Locked);
			CI.SetLinearZMotion(LCM_Locked);
			CI.SetAngularSwing1Limit(ACM_Limited, S.Swing);
			CI.SetAngularSwing2Limit(ACM_Limited, S.Swing);
			CI.SetAngularTwistLimit(ACM_Limited, S.Twist);
			CI.SetDisableCollision(true);
			T->SetDefaultProfile(CI);
			PA->ConstraintSetup.Add(T);
		}
		PA->UpdateBodySetupIndexMap();
		PA->UpdateBoundsBodiesArray();
		UE_LOG(LogBlyskuchRagdoll, Display, TEXT("ragdoll for %s: %d bodies, %d joints"), *Mesh->GetName(), PA->SkeletalBodySetups.Num(),
			PA->ConstraintSetup.Num());
		return PA;
	}
}

UPhysicsAsset* BlyskuchRagdoll::Get(USkeletalMesh* Mesh)
{
	if (!Mesh) return nullptr;
	if (UPhysicsAsset* Have = Mesh->GetPhysicsAsset()) return Have;
	TObjectPtr<UPhysicsAsset>& Slot = Cache().FindOrAdd(Mesh);
	if (!Slot)
	{
		Slot = Build(Mesh);
		if (Slot) Slot->AddToRoot();
	}
	return Slot;
}

bool BlyskuchRagdoll::Throw(USkeletalMeshComponent* Mesh, const FVector& Velocity, const FVector& Spin)
{
	if (!Mesh) return false;
	UPhysicsAsset* PA = Get(Mesh->GetSkeletalMeshAsset());
	if (!PA) return false;
	Mesh->SetPhysicsAsset(PA, true);
	Mesh->SetCollisionProfileName(TEXT("Ragdoll"));
	Mesh->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	Mesh->SetCollisionResponseToChannel(ECC_Pawn, ECR_Ignore);
	Mesh->SetCollisionResponseToChannel(ECC_Camera, ECR_Ignore);
	Mesh->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
	Mesh->SetAllBodiesSimulatePhysics(true);
	Mesh->SetAllBodiesPhysicsBlendWeight(1.f);
	Mesh->WakeAllRigidBodies();
	Mesh->SetAllPhysicsLinearVelocity(Velocity);
	if (!Spin.IsNearlyZero()) Mesh->SetAllPhysicsAngularVelocityInRadians(Spin);
	return Mesh->IsSimulatingPhysics();
}
