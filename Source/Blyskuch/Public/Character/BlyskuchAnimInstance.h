#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimInstanceProxy.h"
#include "BlyskuchAnimInstance.generated.h"

class UAnimSequence;

/** A set of clips for one skeleton (paths come from Content/WorldData/Characters.json). */
struct FBlyskuchAnimSet
{
	UAnimSequence* Idle = nullptr;
	UAnimSequence* Walk = nullptr;
	UAnimSequence* Run = nullptr;
	UAnimSequence* Sit = nullptr;
	float WalkSpeed = 150.f; // cm/s the clip covers when played at rate 1
	float RunSpeed = 290.f;
};

/** Anim graph-free evaluation: at most two clips blended (idle / walk / run / sit), phase-synced locomotion. */
struct FBlyskuchAnimProxy : public FAnimInstanceProxy
{
	FBlyskuchAnimProxy() = default;
	FBlyskuchAnimProxy(UAnimInstance* Instance) : FAnimInstanceProxy(Instance) {}

	struct FLayer
	{
		const UAnimSequence* Seq = nullptr;
		float Time = 0.f;
		float Weight = 0.f;
	};
	FLayer Layers[2];

	virtual void PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds) override;
	virtual bool Evaluate(FPoseContext& Output) override;
};

/**
 * Native anim instance for Jack and the pedestrians: set Speed (cm/s) / bSeated from the owner each frame and the
 * instance picks and blends the clips.
 */
UCLASS(Transient, NotBlueprintable)
class BLYSKUCH_API UBlyskuchAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:
	void SetAnimSet(const FBlyskuchAnimSet& InSet);
	/** clip used while standing still (phone, look around ...); nullptr = the set's idle */
	void SetIdle(UAnimSequence* InIdle) { IdleOverride = InIdle; }

	float Speed = 0.f;       // cm/s, ground speed of the owner
	bool bSeated = false;
	float PlayRateScale = 1.f;

	/** what the proxy evaluates (written on the game thread in NativeUpdateAnimation) */
	FBlyskuchAnimProxy::FLayer Out[2];

protected:
	virtual void NativeUpdateAnimation(float DeltaSeconds) override;
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override { return new FBlyskuchAnimProxy(this); }
	virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy) override { delete InProxy; }

private:
	UPROPERTY(Transient)
	TArray<TObjectPtr<UAnimSequence>> Held;

	FBlyskuchAnimSet Set;
	UAnimSequence* IdleOverride = nullptr;
	float SmoothSpeed = 0.f;
	float Phase = 0.f;      // shared walk / run cycle phase 0..1
	float IdleTime = 0.f;
	float SitTime = 0.f;
};
