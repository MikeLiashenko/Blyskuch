#include "Character/BlyskuchCharacterData.h"

#include "Animation/AnimSequence.h"
#include "Dom/JsonObject.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

const FBlyskuchCharacterData& FBlyskuchCharacterData::Get()
{
	static FBlyskuchCharacterData Data;
	return Data;
}

FBlyskuchCharacterData::FBlyskuchCharacterData()
{
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *(FPaths::ProjectContentDir() / TEXT("WorldData/Characters.json"))))
	{
		UE_LOG(LogTemp, Warning, TEXT("no Characters.json"));
		return;
	}
	TSharedPtr<FJsonObject> Root;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root.IsValid())
	{
		return;
	}
	const TArray<TSharedPtr<FJsonValue>>* List = nullptr;
	if (Root->TryGetArrayField(TEXT("npcs"), List))
	{
		for (const TSharedPtr<FJsonValue>& V : *List)
		{
			const TSharedPtr<FJsonObject> O = V->AsObject();
			if (!O) continue;
			FNpc N;
			N.Name = O->GetStringField(TEXT("name"));
			N.bFemale = O->GetStringField(TEXT("gender")) == TEXT("female");
			N.Mesh = O->GetStringField(TEXT("mesh"));
			Npcs.Add(N);
		}
	}
	const TSharedPtr<FJsonObject>* AnimObj = nullptr;
	if (Root->TryGetObjectField(TEXT("anims"), AnimObj))
	{
		for (const TPair<FString, TSharedPtr<FJsonValue>>& KV : (*AnimObj)->Values)
		{
			const TSharedPtr<FJsonObject> O = KV.Value->AsObject();
			if (!O) continue;
			FAnim A;
			A.Path = O->GetStringField(TEXT("path"));
			double S = 0.0;
			O->TryGetNumberField(TEXT("speed"), S);
			A.Speed = float(S) * 100.f;
			Anims.Add(KV.Key, A);
		}
	}
}

UAnimSequence* FBlyskuchCharacterData::LoadAnim(const FString& Name) const
{
	const FAnim* A = Anims.Find(Name);
	return A ? LoadObject<UAnimSequence>(nullptr, *A->Path) : nullptr;
}

float FBlyskuchCharacterData::AnimSpeed(const FString& Name, float Default) const
{
	const FAnim* A = Anims.Find(Name);
	return A && A->Speed > 1.f ? A->Speed : Default;
}

FBlyskuchAnimSet FBlyskuchCharacterData::MakeSet(bool bFemale, const TCHAR* Walk, const TCHAR* Idle) const
{
	FBlyskuchAnimSet S;
	const FString P = bFemale ? TEXT("f_") : TEXT("m_");
	const FString W = Walk ? FString(Walk) : P + TEXT("walk_neutral_01");
	S.Idle = LoadAnim(Idle ? FString(Idle) : P + TEXT("idle_neutral_01"));
	S.Walk = LoadAnim(W);
	S.Run = LoadAnim(P + TEXT("run_neutral_01"));
	S.Sit = LoadAnim(TEXT("m_sit_chair_idle_neutral_01"));
	S.WalkSpeed = AnimSpeed(W, 130.f);
	S.RunSpeed = AnimSpeed(P + TEXT("run_neutral_01"), 285.f);
	return S;
}
