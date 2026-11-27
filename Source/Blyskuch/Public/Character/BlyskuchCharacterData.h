#pragma once

#include "CoreMinimal.h"
#include "Character/BlyskuchAnimInstance.h"

class UAnimSequence;
class USkeletalMesh;

/** Content/WorldData/Characters.json (written by Tools/character/ue_char_import.py): pedestrians and clips. */
struct BLYSKUCH_API FBlyskuchCharacterData
{
	struct FNpc
	{
		FString Name;
		bool bFemale = false;
		FString Mesh;
	};
	struct FAnim
	{
		FString Path;
		float Speed = 0.f; // cm/s
	};

	static const FBlyskuchCharacterData& Get();

	TArray<FNpc> Npcs;
	TMap<FString, FAnim> Anims;

	UAnimSequence* LoadAnim(const FString& Name) const;
	float AnimSpeed(const FString& Name, float Default) const;
	/** idle / walk / run / sit for a skeleton; Walk picks the clip ("m_walk_fast_01" ...) */
	FBlyskuchAnimSet MakeSet(bool bFemale, const TCHAR* Walk = nullptr, const TCHAR* Idle = nullptr) const;

private:
	FBlyskuchCharacterData();
};
