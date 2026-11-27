#include "Character/BlyskuchAnimInstance.h"

#include "Animation/AnimSequence.h"
#include "AnimationRuntime.h"
#include "Animation/AnimationPoseData.h"

void FBlyskuchAnimProxy::PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds)
{
	FAnimInstanceProxy::PreUpdate(InAnimInstance, DeltaSeconds);
	if (const UBlyskuchAnimInstance* I = Cast<UBlyskuchAnimInstance>(InAnimInstance))
	{
		Layers[0] = I->Out[0];
		Layers[1] = I->Out[1];
	}
}

bool FBlyskuchAnimProxy::Evaluate(FPoseContext& Output)
{
	const FLayer* A = nullptr;
	const FLayer* B = nullptr;
	for (const FLayer& L : Layers)
	{
		if (!L.Seq || L.Weight <= 0.001f) continue;
		if (!A) A = &L; else B = &L;
	}
	if (!A)
	{
		Output.ResetToRefPose();
		return true;
	}
	{
		FAnimationPoseData PD(Output);
		A->Seq->GetAnimationPose(PD, FAnimExtractContext(double(A->Time), false, {}, true));
	}
	if (B)
	{
		FPoseContext Pose2(Output);
		{
			FAnimationPoseData PD2(Pose2);
			B->Seq->GetAnimationPose(PD2, FAnimExtractContext(double(B->Time), false, {}, true));
		}
		FAnimationPoseData InOut(Output);
		const FAnimationPoseData Two(Pose2);
		FAnimationRuntime::BlendTwoPosesTogetherInPlace(InOut, Two, A->Weight / FMath::Max(A->Weight + B->Weight, 1e-4f));
	}
	return true;
}

void UBlyskuchAnimInstance::SetAnimSet(const FBlyskuchAnimSet& InSet)
{
	Set = InSet;
	Held.Reset();
	for (UAnimSequence* S : { Set.Idle, Set.Walk, Set.Run, Set.Sit })
	{
		if (S) Held.Add(S);
	}
	// start every pedestrian at a different point of its cycle
	Phase = FMath::FRand();
	IdleTime = FMath::FRand() * 10.f;
}

void UBlyskuchAnimInstance::NativeUpdateAnimation(float DeltaSeconds)
{
	Super::NativeUpdateAnimation(DeltaSeconds);
	const float Dt = FMath::Min(DeltaSeconds, 0.1f);
	Out[0] = {};
	Out[1] = {};
	auto Len = [](const UAnimSequence* S) { return S ? FMath::Max(S->GetPlayLength(), 0.05f) : 1.f; };

	if (bSeated && Set.Sit)
	{
		SitTime = FMath::Fmod(SitTime + Dt, Len(Set.Sit));
		Out[0] = { Set.Sit, SitTime, 1.f };
		return;
	}
	SmoothSpeed = FMath::FInterpTo(SmoothSpeed, Speed, Dt, 8.f);
	const float V = SmoothSpeed;
	UAnimSequence* Idle = IdleOverride ? IdleOverride : Set.Idle;
	IdleTime += Dt;
	const float Ws = Set.WalkSpeed, Rs = FMath::Max(Set.RunSpeed, Set.WalkSpeed + 1.f);

	if (!Set.Walk || V < 4.f)
	{
		if (Idle) Out[0] = { Idle, FMath::Fmod(IdleTime, Len(Idle)), 1.f };
		return;
	}
	const float Lw = Len(Set.Walk), Lr = Len(Set.Run);
	float Cycle, WIdle = 0.f, WWalk = 0.f, WRun = 0.f;
	if (V <= Ws || !Set.Run)
	{
		// below the walk clip's speed: slow the clip down a little and fade in from idle
		const float K = FMath::Clamp(V / Ws, 0.f, 1.f);
		const float Rate = V > Ws ? FMath::Min(V / Ws, 1.6f) : FMath::Max(K, 0.65f);
		WWalk = FMath::Clamp((K - 0.05f) / 0.45f, 0.f, 1.f);
		WIdle = 1.f - WWalk;
		Cycle = Lw / Rate;
	}
	else if (V <= Rs)
	{
		const float Al = (V - Ws) / (Rs - Ws);
		WRun = Al;
		WWalk = 1.f - Al;
		// both clips cover V per cycle when their cycle lengths are blended in proportion
		Cycle = FMath::Lerp(Lw * Ws / V, Lr * Rs / V, Al);
	}
	else
	{
		WRun = 1.f;
		Cycle = Lr / FMath::Min(V / Rs, 1.8f);
	}
	Phase = FMath::Fmod(Phase + Dt * PlayRateScale / FMath::Max(Cycle, 0.05f), 1.f);
	int32 k = 0;
	if (WIdle > 0.001f && Idle) Out[k++] = { Idle, FMath::Fmod(IdleTime, Len(Idle)), WIdle };
	if (WWalk > 0.001f) Out[k++] = { Set.Walk, Phase * Lw, WWalk };
	if (WRun > 0.001f && k < 2) Out[k++] = { Set.Run, Phase * Lr, WRun };
}
