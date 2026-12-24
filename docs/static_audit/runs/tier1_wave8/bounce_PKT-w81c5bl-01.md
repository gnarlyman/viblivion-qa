# Bounce slices for PKT-w81c5bl-01


=== src/TESShared/TESScriptFunctions.cpp:11997 ===
11997:     { "DeleteFullActorCopy", "", FUNCTION_DELETE_FULL_COPY, "", true, 0, 0, 0, &Script::DeleteFullCopyFunction, &ScriptCompiler::StandardCompile, 0, false, true },

=== src/TESShared/TESObjectREFR.cpp:7870-7925 ===
7870:         AttachSound(true);
7871:         if (!GetDelete() && GetObjectReference()
7872:             && (GetObjectReference()->GetFormType() == LIGH_ID || GetObjectReference()->GetFormType() == ACTI_ID || !IsMarker()))
7873:         {
7874: #if OBLIVION_VERSION < OBLIVION_1_2_0214
7875:             if (!bUseMultiThreadedTrees.uValue.b && GetObjectReference()->GetFormType() == TREE_ID)
7876:                 tes->AttachModel(this, pParentCell, 0, 0);
7877:             else
7878: #endif
7879:             { TESObjectCELL* pCell = pParentCell; pModelLoader->QueueReference(this, tes->GetCellPriority(pCell, 0)); }
7880:         }
7881:         if (Get3D() && GetObjectReference() && GetObjectReference()->GetFormType() == LIGH_ID)
7882:         {
7883:             REFR_LIGHT* plight = m_Extra.GetLight();
7884:             if (plight && plight->spLight)
7885:                 BSShaderManager::GetShadowSceneNode(0)->UpdateLight(plight->spLight);
7886:         }
7887:     }
7888:     if (pmob)
7889:     {
7890:         pmob->ChangeProcessLevel();
7891:         if (pmob->IsActor() && pmob->GetCurrentAIProcess())
7892:         {
7893:             pmob->GetCurrentAIProcess()->UpdateMissedPackages((Actor*)pmob, 1);
7894:             ((Character*)pmob)->EvaluatePackage();
7895:             if (pmob->GetCurrentAIProcess()->GetProcessLevel())
7896:                 pmob->Process(0.0f);
7897:         }
7898:     }
7899:     pPlayer->CheckForQuestTargetUpdate(this);
7900:     for (BSSimpleList<TESObjectREFR*>* plist = GetEnableStateChildList(); plist; plist = plist->m_pkNext)
7901:     {
7902:         if (plist->IsEmpty())
7903:             break;
7904:         TESObjectREFR* pchild = plist->m_item;
7905:         if (pchild->GetEnableStateInverse())
7906:             pchild->Disable();
7907:         else
7908:             pchild->Enable();
7909:     }
7910: }
7911: 
7912: class TESFile;
7913: class TESObjectREFR;
7914: class ChangeData;
7915: struct LoadFormHeader;
7916: struct ExpiredCellData;
7917: template <class T> class NiTSimpleList;
7918: 
7919: // FUNCTION PC1.2.1 0x004D97B0 XB1.2.1 0x822248F0 PC1.2 0x004D97B0 PC1.1 0x004D4080 PC1.0 0x004D4250 XB1.0 ?.
7920: template NiTMapBase<NiTPointerAllocator<unsigned int >, TESObjectREFR*, bool >::~NiTMapBase();
7921: 
7922: 
7923: // FUNCTION PC1.2.1 0x004D97D0 XB1.2.1 0x82224A78 PC1.2 0x004D97D0 PC1.1 0x004D4110 PC1.0 0x004D42E0 XB1.0 ?.
7924: 
7925: // Name src: OR PDB.

=== src/Oblivion/AI/LowProcess.cpp UpdateFollowers callers (0) ===

=== src/Oblivion/AI/HighProcess.cpp UpdateFollowers callers (0) ===

=== DeleteFullActorCopy grep ===

=== src\TESShared\TESScriptFunctions.cpp:11997 ===
11995:     { "IsPlayerMovingIntoNewSpace", "", FUNCTION_IS_PLAYER_MOVINGINTO_NEW_SPACE, "", false, 0, 0, 0, &Script::IsPlayerMovingIntoNewSpaceFunction, &ScriptCompiler::StandardCompile, &Script::IsPlayerMovingIntoNewSpaceConditionFunction, false, false },
11996:     { "CreateFullActorCopy", "", FUNCTION_CREATE_FULL_COPY, "", true, 0, 0, 0, &Script::CreateFullCopyFunction, &ScriptCompiler::StandardCompile, 0, false, true },
11997:     { "DeleteFullActorCopy", "", FUNCTION_DELETE_FULL_COPY, "", true, 0, 0, 0, &Script::DeleteFullCopyFunction, &ScriptCompiler::StandardCompile, 0, false, true },
11998:     { "GetTimeDead", "", FUNCTION_GET_TIME_DEAD, "", true, 0, 0, 0, &Script::GetTimeDeadFunction, &ScriptCompiler::StandardCompile, &Script::GetTimeDeadConditionFunction, false, false },
11999:     { "GetPlayerHasLastRiddenHorse", "", FUNCTION_GET_PLAYER_HAS_LASTHORSERIDDEN, "", false, 0, 0, 0, &Script::GetPlayerHasLastRiddenHorseFunction, &ScriptCompiler::StandardCompile, &Script::GetPlayerHasLastRiddenHorseConditionFunction, false, false },
12000: #if OBLIVION_VERSION >= OBLIVION_1_1_425 // 1.0: a console command (0x157)
12001:     { "PurgeCellBuffers", "pcb", FUNCTION_PURGECELLBUFFERS, "Forcibly unloads all unattached cells in cell buffers.", false, 0, 0, 0, &Script::PurgeCellBuffers, &ScriptCompiler::StandardCompile, 0, false, false },
12002: #endif
12003: #if OBLIVION_VERSION >= OBLIVION_1_2_0214
12004:     { "SetPlayerInSEWorld", "SPInSE", FUNCTION_TOGGLE_PLAYER_IN_SE_WORLD, "", false, 0, 1, g_akParams_Int, &Script::SetPlayerInSEFunction, &ScriptCompiler::StandardCompile, 0, false, false },
12005:     { "GetPlayerInSEWorld", "gpInSE", FUNCTION_GET_PLAYER_IN_SE_WORLD, "", false, 0, 0, 0, &Script::GetPlayerInSEFunction, &ScriptCompiler::StandardCompile, &Script::GetPlayerInSEWorldConditionFunction, false, false },
12006:     { "PushActorAway", "", FUNCTION_PUSH_ACTOR_AWAY, "", true, 0, 2, g_akParams_Objectref_Int, &Script::PushActorAwayFunction, &ScriptCompiler::StandardCompile, 0, false, false },
12007:     { "SetActorsAI", "", FUNCTION_SET_ACTORS_AI, "", true, 0, 1, g_akParams_Int, &Script::SetActorsAIFunction, &ScriptCompiler::StandardCompile, 0, false, false },
12008:     { "ClearOwnership", "", FUNCTION_CLEAR_OWNERSHIP, "", true, 0, 0, 0, &Script::ClearOwnershipFunction, &ScriptCompiler::StandardCompile, 0, false, false },
12009:     { "ADD NEW FUNCTIONS BEFORE THIS ONE!!!", "", FUNCTION_SELECT_ARCHETYPE, 0, false, 0, 0, 0, 0, 0, 0, false, false },
12010: #else
12011:     // 1.0 ends the table before PurgeCellBuffers, 1.1 after it.
12012: #if OBLIVION_VERSION < OBLIVION_1_1_425
12013:     { "ADD NEW FUNCTIONS BEFORE THIS ONE!!!", "", FUNCTION_PURGECELLBUFFERS, 0, false, 0, 0, 0, 0, 0, 0, false, false },
12014: #else
12015:     { "ADD NEW FUNCTIONS BEFORE THIS ONE!!!", "", FUNCTION_TOGGLE_PLAYER_IN_SE_WORLD, 0, false, 0, 0, 0, 0, 0, 0, false, false },
12016: #endif
12017: #endif
12018: };
12019: 
12020: #define CONSOLE_OP_SHIFT (OBLIVION_VERSION < OBLIVION_1_1_425)
12021: // Console commands by opcode - 0x100.
12022: // GLOBAL PC1.2.1 0x00B0B420 XB1.2.1 ? PC1.2 0x00B0B420 PC1.1 0x00ACC4E0 PC1.0 0x00AB6EE0 XB1.0 ?. Name src: OR PDB
12023: SCRIPT_FUNCTION scriptConsole[270] = {
12024:     { "Show", "TST", FUNCTION_SHOW, "Show global scripts and variables.", false, 0, 1, g_akParams_Float, &Script::ShowFunction, &ScriptCompiler::StandardCompile, 0, false, false },
12025:     { "ShowVars", "SV", FUNCTION_SHOW_VARS, "Show variables on object. [player->sv]", true, 0, 0, 0, &ShowVarsFunction, &ScriptCompiler::StandardCompile, 0, false, false },
12026:     { "ShowQuestVars", "SQV", FUNCTION_SHOW_QUEST_VARS, "Show quest variables. [svq QuestID]", false, 0, 1, g_akParams_Quest, &Script::ShowQuestVarsFunction, &ScriptCompiler::StandardCompile, 0, false, false },
