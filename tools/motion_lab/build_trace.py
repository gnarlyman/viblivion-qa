"""Compile an isolated physics clock QA build, writing no source files in the game checkout.

Run in the experimental game worktree with VIBQA_HOME set to the isolated QA run root.
"""

import os
import sys
from pathlib import Path

root = Path.cwd()
sys.path.insert(0, str(root / "toolchain"))
import build_x64 as b  # noqa: E402

out = Path(os.environ["VIBQA_HOME"]).resolve()
(out / "traces").mkdir(exist_ok=True)
src = root / "src/Oblivion/Misc/Main.cpp"
body = src.read_bytes().decode("latin1").replace("\r\n", "\n")


def put(where, what):
    global body
    assert body.count(where) == 1, where
    body = body.replace(where, what)


put(
    "void Main::OnIdle()\n{",
    r"""
#include <hkutilities/charactercontrol/characterproxy/hkCharacterProxy.h>
static FILE* testTrace;
static FILE* contactTrace;
FILE* wallTrace;
int testFrame;
static int testW, testE, testDX, testDY, testCount, testKeys;
static float testDt;
extern unsigned int testExecuted;
static void RecordPose(NiNode* root, PlayerCharacter* player)
{
    if (!testTrace) {
        char folder[1024]={};
        GetCurrentDirectoryA(1024,folder);
        const char* pos=strrchr(folder,'\\');
        if (!pos || strncmp(pos+1,"vib_run_",8)!=0) return;
        char name[1280];
        sprintf(name,"ROOTPATH\\traces\\%s.csv",pos+1);
        testTrace=fopen(name,"w");
        if (!testTrace) return;
        sprintf(name,"ROOTPATH\\traces\\%s_contacts.csv",pos+1);
        contactTrace=fopen(name,"w");
        sprintf(name,"ROOTPATH\\traces\\%s_query.csv",pos+1);
        wallTrace=fopen(name,"w");
        if (contactTrace) fprintf(contactTrace,"frame,index,normalX,normalY,normalZ,distance\n");
        fprintf(testTrace,"frame,mode,w,e,dx,dy,ticks,executed,alpha,x,y,z,yaw,pitch,cx,cy,cz,r00,r01,r12,r10,r11,r20,r21,vx,vy,vz,nx,ny,nz,third,dt,keys,sneak,run,swim,jump,mount,vanity,hx,hy,hz\n");
    }
    if (contactTrace && (testDX || testDY || testKeys) && player->GetCharController()) {
        hkCharacterProxy* proxy=(hkCharacterProxy*)player->GetCharController()->GethkObject();
        if (proxy) {
            const hkArray<hkRootCdPoint>& contacts=proxy->getManifold();
            for (int j=0;j<contacts.getSize();++j){
                const hkContactPoint& contact=contacts[j].m_contact;
                const hkVector4& n=contact.getSeparatingNormal();
                fprintf(contactTrace,"%d,%d,%.7f,%.7f,%.7f,%.7f\n",testFrame,j,n(0),n(1),n(2),contact.getDistance());
            }
        }
        fflush(contactTrace);
    }
    NiPoint3 p=player->GetData()->Location;
    NiPoint3 c=root->GetTranslate();
    NiMatrix3 r=root->GetRotate();
    NiAVObject* rig = player->Get3D(false);
    NiAVObject* hands = player->Get3D(true);
    NiPoint3 h = hands ? hands->GetWorldTranslate() : NiPoint3::ZERO;
    TESObjectREFR* npc = dynamic_cast<TESObjectREFR*>(TESForm::GetFormByNumericID(0x185FE1));
    NiPoint3 v = rig ? rig->GetWorldTranslate() : NiPoint3::ZERO;
    NiPoint3 n = npc && npc->Get3D() ? npc->Get3D()->GetWorldTranslate() : NiPoint3::ZERO;
    fprintf(testTrace,"%d,%u,%d,%d,%d,%d,%d,%u,%.7f,%.6f,%.6f,%.6f,%.8f,%.8f,%.6f,%.6f,%.6f,%.8f,%.8f,%.8f,%.8f,%.8f,%.8f,%.8f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%d,%.8f,%d,%d,%d,%d,%d,%d,%d,%.6f,%.6f,%.6f\n",
        testFrame,bhkWorld::iClockMode,testW,testE,testDX,testDY,testCount,testExecuted,bhkWorld::fInterpAlpha,
        p.x,p.y,p.z,player->GetHeading(),player->GetAngleX(),c.x,c.y,c.z,r.GetEntry(0,0),r.GetEntry(0,1),r.GetEntry(1,2),r.GetEntry(1,0),r.GetEntry(1,1),r.GetEntry(2,0),r.GetEntry(2,1),v.x,v.y,v.z,n.x,n.y,n.z,int(player->Is3rdPerson()),testDt,testKeys,int(player->IsSneaking()),int(player->IsRunning()),int(player->IsSwimming()),int(player->IsJumping()),int(player->GetHorse()!=nullptr),int(GetVanityMode()),h.x,h.y,h.z);
    fflush(testTrace);
}
void Main::OnIdle()
{""".replace("ROOTPATH", str(out).replace("\\", "/")),
)
put(
    "    pControls->Poll();\n#endif",
    r"""    pControls->Poll();
    ++testFrame;
    testExecuted = 0;
    testDt = appTimer.GetSeconds();
    testKeys = 0;
    const int scancodes[] = {17,30,31,32,18,42,29,19,57,16,58,56};
    for (int i=0; i<12; ++i)
        if (pControls->GetKeyboardButton(scancodes[i], TF_NORMAL)) testKeys |= 1<<i;
    testW = pControls->GetKeyboardButton(17, TF_PRESSED)
          + 2*pControls->GetKeyboardButton(30, TF_PRESSED)
          + 4*pControls->GetKeyboardButton(32, TF_PRESSED);
    testE = pControls->GetKeyboardButton(18, TF_PRESSED);
    testDX = pControls->GetMouseAxis(1);
    testDY = pControls->GetMouseAxis(2);
    testCount = bhkWorld::QSteps();
#endif""",
)
put(
    "    // Refraction and reflection of the water the camera sees.",
    "    if (!apDestination && !Interface::GetMenuMode()) "
    "RecordPose(Main::spWorldRoot->GetCameraRoot(),pPlayer);\n"
    "    // Refraction and reflection of the water the camera sees.",
)
if os.environ.get("VIBQA_PAD_TRACE") == "1":
    # Read both paths after the game's normal poll. The menu path inverts
    # stick Y. Movement consumes the rescaled DirectInput-style axes.
    put("static float testDt;", "static float testDt; static int testPad[9];")
    put(
        "    testCount = bhkWorld::QSteps();",
        """    testCount = bhkWorld::QSteps();
    const auto& raw = pControls->kPads[0].kState.Gamepad;
    testPad[0] = pControls->kPads[0].bConnected;
    testPad[1] = raw.sThumbLX; testPad[2] = raw.sThumbLY;
    testPad[3] = raw.sThumbRX; testPad[4] = raw.sThumbRY;
    const int axes[] = {1,2,3,6};
    for(int j=0;j<4;++j) testPad[5+j] = pControls->GetJoystickAxis(0,axes[j]);""",
    )
    put("vanity,hx,hy,hz", "vanity,hx,hy,hz,pad,lx,ly,rx,ry,joyX,joyY,lookX,lookY")
    put(
        r'%.6f,%.6f,%.6f\n",' + "\n        testFrame,bhkWorld",
        r'%.6f,%.6f,%.6f,%d,%d,%d,%d,%d,%d,%d,%d,%d\n",' + "\n        testFrame,bhkWorld",
    )
    put("h.x,h.y,h.z);", "h.x,h.y,h.z," + ",".join(f"testPad[{i}]" for i in range(9)) + ");")
# The optional companion trace qualifies the market test using the real
# races, locomotion flag, simulation position and rendered head/root poses.
if ref := os.environ.get("VIBQA_MOTION_NPC"):
    put("GetFormByNumericID(0x185FE1)", f"GetFormByNumericID(0x{int(ref, 16):08X})")
    put("static FILE* testTrace;", "static FILE* testTrace; static FILE* marketTrace;")
    put(
        'testTrace=fopen(name,"w");',
        r"""testTrace=fopen(name,"w");
        sprintf(name,"ROOTPATH/traces/%s_market.csv",pos+1);
        marketTrace=fopen(name,"w");
        if (marketTrace) fprintf(marketTrace,"frame,playerRace,npcRace,running,x,y,z,"
            "headX,headY,headZ,footX,footY,footZ\n");""".replace("ROOTPATH", out.as_posix()),
    )
    put(
        "fflush(testTrace);",
        r"""fflush(testTrace);
    Actor* actor=dynamic_cast<Actor*>(npc);
    if (marketTrace && actor && actor->Get3D() && actor->GetRace() && player->GetRace()) {
        NiPoint3 a=actor->GetData()->Location;
        NiAVObject* head=actor->Get3D()->GetObjectByName("Bip01 Head");
        NiAVObject* foot=actor->Get3D()->GetObjectByName("Bip01 L Foot");
        NiPoint3 b=head?head->GetWorldTranslate():NiPoint3::ZERO;
        NiPoint3 d=foot?foot->GetWorldTranslate():NiPoint3::ZERO;
        fprintf(marketTrace,"%d,%u,%u,%d,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f\n",
            testFrame,player->GetRace()->GetFormID(),actor->GetRace()->GetFormID(),int(actor->IsRunning()),
            a.x,a.y,a.z,b.x,b.y,b.z,d.x,d.y,d.z);
        fflush(marketTrace);
    }""",
    )
if os.environ.get("VIBQA_CAMERA_TRACE") == "1":
    put("static FILE* testTrace;", "FILE* cameraTrace; static FILE* testTrace;")
    put(
        'testTrace=fopen(name,"w");',
        r"""testTrace=fopen(name,"w");
        sprintf(name,"ROOTPATH/traces/%s_camera.csv",pos+1);
        cameraTrace=fopen(name,"w");
        if (cameraTrace) fprintf(cameraTrace,"frame,sampled,snap,dt,desired,hit,center,probes,"
            "clearance,before,zoom,minDist,"
            "maxDist,after,fade,alpha,ax,ay,az,px,py,pz,extraUs\n");""".replace("ROOTPATH", out.as_posix()),
    )
if os.environ.get("VIBQA_SUPPORT_TRACE") == "1":
    put("static FILE* testTrace;", "void* trackedController; FILE* supportTrace; static FILE* testTrace;")
    put(
        'testTrace=fopen(name,"w");',
        r"""testTrace=fopen(name,"w");
        sprintf(name,"ROOTPATH/traces/%s_support.csv",pos+1);
        supportTrace=fopen(name,"w");
        if (supportTrace) fprintf(supportTrace,"frame,dt,oldState,newState,trueSupport,candidate,supported,"
            "still,jumping,normalZ,preX,preZ,castX,castZ,postX,postZ,distance,cast\n");""".replace(
            "ROOTPATH", out.as_posix()
        ),
    )
    put("    ++testFrame;", "    ++testFrame;\n    trackedController=pPlayer->GetCharController();")
if os.environ.get("VIBQA_MOUNT_TRACE") == "1":
    put("static FILE* testTrace;", "FILE* mountTrace; static FILE* testTrace;")
    put(
        'testTrace=fopen(name,"w");',
        r"""testTrace=fopen(name,"w");
        sprintf(name,"ROOTPATH/traces/%s_mount.csv",pos+1);
        mountTrace=fopen(name,"w");
        if (mountTrace) fprintf(mountTrace,"frame,stage,flags,clip,state,dt,animTime,"
            "dx,dy,x,y,z,rigX,rigY,rigZ\n");""".replace("ROOTPATH", out.as_posix()),
    )
    put(
        "    NiPoint3 p=player->GetData()->Location;",
        r"""    Actor* horse=player->GetPlayerDrivenMount();
    if (mountTrace && horse && horse->Get3D()) {
        NiPoint3 a=horse->GetData()->Location;
        NiPoint3 b=horse->Get3D()->GetWorldTranslate();
        fprintf(mountTrace,"%d,draw,%u,-,-1,%.9f,0,0,0,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f\n",
            testFrame,unsigned(horse->GetCurrentAIProcess()->GetMoveMode()),testDt,a.x,a.y,a.z,b.x,b.y,b.z);
        fflush(mountTrace);
    }
    NiPoint3 p=player->GetData()->Location;""",
    )
if os.environ.get("VIBQA_ANIM_TRACE") == "1" or os.environ.get("VIBQA_MOUNT_TRACE") == "1":
    put(
        "static FILE* testTrace;",
        "FILE* animTrace; FILE* blendTrace; void* traceAccum[2]; static FILE* testTrace;",
    )
    put(
        'testTrace=fopen(name,"w");',
        r"""testTrace=fopen(name,"w");
        sprintf(name,"ROOTPATH/traces/%s_anim.csv",pos+1);
        animTrace=fopen(name,"w");
        sprintf(name,"ROOTPATH/traces/%s_blend.csv",pos+1);
        blendTrace=fopen(name,"w");
        if (blendTrace)
            fprintf(blendTrace,"frame,first,time,last,slot,priority,weight,ease,norm,x,y,z\n");
        if (animTrace)
            fprintf(animTrace,"frame,first,time,old,state,last,start,end,new,newstate,blend\n");""".replace(
            "ROOTPATH", out.as_posix()
        ),
    )
if os.environ.get("VIBQA_ANIM_TRACE") == "1":
    put("static FILE* testTrace;", "FILE* rootTrace; static FILE* testTrace;")
    put(
        'testTrace=fopen(name,"w");',
        r"""testTrace=fopen(name,"w");
        sprintf(name,"ROOTPATH/traces/%s_root.csv",pos+1);
        rootTrace=fopen(name,"w");
        if (rootTrace)
            fprintf(rootTrace,"frame,dt,third,drawn,flags,first,body,arms,clip,state,blend,x,y,z,px,py,pz\n");""".replace(
            "ROOTPATH", out.as_posix()
        ),
    )
if "iClockMode" not in (root / "src/BSHavok/bhkWorld.h").read_text(encoding="latin1"):
    put("testFrame,bhkWorld::iClockMode,", "testFrame,6U,")
(out / "Main.cpp").write_bytes(body.encode("latin1"))
world = root / "src/BSHavok/bhkWorld.cpp"
body = world.read_bytes().decode("latin1").replace("\r\n", "\n")
put("bool bhkWorld::bFixedStepInterp;", "unsigned int testExecuted;\nbool bhkWorld::bFixedStepInterp;")
put("                --ilocalSteps;", "                --ilocalSteps;\n                ++testExecuted;")
(out / "bhkWorld.cpp").write_bytes(body.encode("latin1"))
overlays = [src, world]
if os.environ.get("VIBQA_CAMERA_TRACE") == "1":
    camera = root / "src/Oblivion/AI/PlayerCharacter.cpp"
    body = camera.read_text(encoding="latin1")
    put(
        "    float fhitDistance = dir.Unitize();",
        """    float fhitDistance = dir.Unitize();
    bool traceHit = false;
    float traceCenter = fhitDistance;
    int traceProbes = 0;
    double traceMicros = 0.0;
    const float traceDesired = fhitDistance, traceBefore = fChaseDistance;""",
    )
    put(
        "            fhitDistance = to.Length();",
        "            traceHit = true;\n            traceCenter = fhitDistance = to.Length();",
    )
    if "auto clearance = [&](float angle)" in body or "pCameraCaster->Clearance(" in body:
        timer_start = "        const float radius = (cameraLocation - *apTargetPos).Length();"
        timer_end = (
            "    }\n#endif\n    float fZoom = fChase3rdPersonZUnitsPerSecond.uValue.f"
            " * appTimer.GetSeconds();"
        )
        put(
            timer_start,
            """        // As in build_wall.py, profile with the system monotonic
        // counter. The ordinary game imports use the simulated clock.
        using TraceCounter = BOOL (WINAPI*)(LARGE_INTEGER*);
        static HMODULE kernel=GetModuleHandleW(L"kernel32.dll");
        static auto counter=reinterpret_cast<TraceCounter>(GetProcAddress(kernel,"QueryPerformanceCounter"));
        static auto frequency=
            reinterpret_cast<TraceCounter>(GetProcAddress(kernel,"QueryPerformanceFrequency"));
        LARGE_INTEGER traceStart,traceStop,traceFrequency;
        const bool timed=counter && frequency && frequency(&traceFrequency) && traceFrequency.QuadPart>0
            && counter(&traceStart);
"""
            + timer_start,
        )
        put(
            timer_end,
            """        if (timed && counter(&traceStop))
            traceMicros=1e6*double(traceStop.QuadPart-traceStart.QuadPart)/double(traceFrequency.QuadPart);
"""
            + timer_end,
        )
        if "pCameraCaster->Clearance(" in body:
            put(
                "const float gap = pCameraCaster->Clearance(",
                "++traceProbes; const float gap = pCameraCaster->Clearance(",
            )
        else:
            put(
                "auto clearance = [&](float angle) -> float {",
                "auto clearance = [&](float angle) -> float { ++traceProbes;",
            )
    end = "    *apCameraPos = *apTargetPos + dir * fChaseDistance;"
    has_chase_target = "s_chaseTarget" in body
    sampled_expr = "int(s_chaseTarget.sampling)" if has_chase_target else "0"
    put(
        end,
        end
        + r"""
    extern int testFrame;
    extern FILE* cameraTrace;
    if (cameraTrace) {
        fprintf(cameraTrace, "%d,%d,%d,%.9f,%.6f,%d,%.6f,%d,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%d,%.6f,"
            "%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.3f\n", testFrame,"""
        + sampled_expr
        + r""",int(abSnapXY),
            appTimer.GetSeconds(),traceDesired,int(traceHit),traceCenter,traceProbes,fhitDistance,traceBefore,fZoom,
            fVanityModeWheelMin.uValue.f,fVanityModeWheelMax.uValue.f,fChaseDistance,int(bFadeOut),
            fPlayerCameraAlpha,apTargetPos->x,apTargetPos->y,apTargetPos->z,apCameraPos->x,apCameraPos->y,apCameraPos->z,traceMicros);
    }""",
    )
    (out / "PlayerCharacter.cpp").write_bytes(body.encode("latin1"))
    overlays.append(camera)
if os.environ.get("VIBQA_ANIM_TRACE") == "1" or os.environ.get("VIBQA_MOUNT_TRACE") == "1":
    anim = root / "src/TESShared/Animation.cpp"
    body = anim.read_text(encoding="latin1")
    put(
        "    if (!apSeq || asNewGroup == 0xFF)",
        r"""    extern int testFrame;
    extern FILE* animTrace;
    if (animTrace && esection == 0 && pPlayer && apSeq && plastSequence
        && (pAnimRoot == pPlayer->Get3D(false) || pAnimRoot == pPlayer->Get3D(true)))
    {
        struct Probe : NiControllerSequence
        {
            static float start(NiControllerSequence* seq) { return seq->*(&Probe::m_fStartTime); }
            static float end(NiControllerSequence* seq) { return seq->*(&Probe::m_fEndTime); }
        };
        fprintf(animTrace,"%d,%d,%.9f,%s,%u,%.9g,%.9g,%.9g,%s,%d,%d\n",
            testFrame,int(pAnimRoot==pPlayer->Get3D(true)),time,plastSequence->GetName(),
            eOldState,plastSequence->GetLastTime(),Probe::start(plastSequence),Probe::end(plastSequence),
            apSeq->GetName(),int(apSeq->GetState()),int(apSeq->GetAnimGroup()->GetBlendFrames()));
        fflush(animTrace);
    }
    if (!apSeq || asNewGroup == 0xFF)""",
    )
    put(
        "    // Action times of the playing sequences.",
        """    extern void* traceAccum[2];
    if (pPlayer && ownerObject == pPlayer)
        traceAccum[pAnimRoot == pPlayer->Get3D(true)] = pAccumRoot;
    // Action times of the playing sequences.""",
    )
    if os.environ.get("VIBQA_MOUNT_TRACE") == "1":
        marker = "        movementDelta.z = pAccumRoot->GetAt(0)->GetLocalTransform().m_Translate.z - flastZ;"
        put(
            marker,
            marker
            + r"""
        extern FILE* mountTrace;
        extern int testFrame;
        if (mountTrace && pPlayer && ownerObject == pPlayer->GetPlayerDrivenMount())
        {
            BSAnimGroupSequence* seq = pCurrentSequence[0];
            NiPoint3 a=ownerObject->GetData()->Location;
            fprintf(mountTrace, "%d,sample,%u,%s,%d,%.9f,%.9f,%.7f,%.7f,%.6f,%.6f,%.6f,0,0,0\n",
                testFrame,unsigned(pactor->GetCurrentAIProcess()->GetMoveMode()),seq ? seq->GetName() : "-",
                seq ? int(seq->GetState()) : -1,fSecondsPassed,time,
                movementDelta.x,movementDelta.y,a.x,a.y,a.z);
        }""",
        )
    (out / anim.name).write_bytes(body.encode("latin1"))
    overlays.append(anim)
    blend = root / "src/Gamebryo2.0/CORELIBS/NiAnimation/NiBlendAccumTransformInterpolator.cpp"
    body = "#include <stdio.h>\n" + blend.read_text(encoding="latin1")
    put(
        "        bReturnValue = BlendValues(fTime, pkInterpTarget, kValue);",
        r"""        extern int testFrame;
        extern FILE* blendTrace;
        extern void* traceAccum[2];
        if (blendTrace && pkInterpTarget && (traceAccum[0]==pkInterpTarget || traceAccum[1]==pkInterpTarget))
        {
            for (unsigned char j=0; j<m_ucArraySize; ++j)
            {
                const InterpArrayItem& item=m_pkInterpArray[j];
                const NiQuatTransform& delta=m_pkAccumArray[j].m_kDeltaValue;
                if (!item.m_spInterpolator || !delta.IsTranslateValid()) continue;
                NiPoint3 v=delta.GetTranslate();
                fprintf(blendTrace,"%d,%d,%.9f,%.9f,%d,%d,%.8f,%.8f,%.8f,%.8f,%.8f,%.8f\n",
                    testFrame,traceAccum[1]==pkInterpTarget,fTime,m_fLastTime,j,int(item.m_cPriority),
                    item.m_fWeight,item.m_fEaseSpinner,item.m_fNormalizedWeight,v.x,v.y,v.z);
            }
            fflush(blendTrace);
        }
        bReturnValue = BlendValues(fTime, pkInterpTarget, kValue);""",
    )
    (out / blend.name).write_bytes(body.encode("latin1"))
    overlays.append(blend)
if os.environ.get("VIBQA_SUPPORT_TRACE") == "1":
    controller = root / "src/BSHavok/bhkCharacterController.cpp"
    body = controller.read_bytes().decode("latin1").replace("\r\n", "\n")
    put(
        "                SetSupported(bOnGround);",
        """                extern void* trackedController;
                extern FILE* supportTrace;
                extern int testFrame;
                const bool sample = supportTrace && trackedController==this && pp;
                const int before = int(GetState());
                hkVector4 incoming = rVelocity;
                SetSupported(bOnGround);""",
    )
    put(
        "                if (brunIntegrate)\n                {",
        "                hkVector4 castVelocity=rVelocity;\n"
        "                if (brunIntegrate)\n                {",
    )
    put(
        "                if (gElevator && !GetFlag(JUMPING))",
        r"""                if (sample)
                {
                    const auto& contacts=pp->getManifold();
                    const auto& out=pp->getLinearVelocity();
                    float nearest=999.0f;
                    for (int n=0;n<contacts.getSize();++n)
                    {
                        const auto& c=contacts[n].m_contact;
                        if (c.getSeparatingNormal()(2)>0.0f && c.getDistance()<nearest)
                            nearest=c.getDistance();
                    }
                    fprintf(supportTrace,"%d,%.8f,%d,%d,%d,%d,%d,%d,%d,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%d\n",
                        testFrame,rStep.m_deltaTime,before,int(GetState()),int(bsupported),int((uiFlags>>9)&1),
                        int(bOnGround),int(bStill),int((uiFlags&JUMPING)!=0),hkSupportNorm(2),
                        incoming(0),incoming(2),castVelocity(0),castVelocity(2),out(0),out(2),nearest,int(brunIntegrate));
                    fflush(supportTrace);
                }
                if (gElevator && !GetFlag(JUMPING))""",
    )
    (out / controller.name).write_bytes(body.encode("latin1"))
    overlays.append(controller)
if os.environ.get("VIBQA_CONTACT_SUBSTEP") == "1":
    mobile = root / "src/Oblivion/AI/MobileObject.cpp"
    body = mobile.read_bytes().decode("latin1").replace("\r\n", "\n")
    put(
        "            const bool immediate = fast || transition;",
        """            bool constrained = false;
            const hkCharacterProxy* proxy = (hkCharacterProxy*)controller->GethkObject();
            if (active && proxy)
            {
                const hkArray<hkRootCdPoint>& walls = proxy->getManifold();
                for (int i = 0; i < walls.getSize(); ++i)
                {
                    const hkVector4& n = walls[i].m_contact.getSeparatingNormal();
                    if (n(2) < proxy->m_maxSlopeCosine && n(0)*input.x + n(1)*input.y < 0.0f)
                    {
                        constrained = true;
                        break;
                    }
                }
            }
            const bool immediate = fast || transition || constrained;""",
    )
    (out / "MobileObject.cpp").write_bytes(body.encode("latin1"))
    overlays.append(mobile)
if os.environ.get("VIBQA_READ_WALL") == "1":
    mobile = root / "src/Oblivion/AI/MobileObject.cpp"
    body = mobile.read_bytes().decode("latin1").replace("\r\n", "\n")
    put(
        "#include <hkutilities/charactercontrol/characterproxy/hkCharacterProxy.h>",
        """#include <hkutilities/charactercontrol/characterproxy/hkCharacterProxy.h>
#include <hkcollide/agent/hkProcessCollisionInput.h>
#include <hkcollide/collector/pointcollector/hkAllCdPointCollector.h>
#include <hkcollide/dispatch/hkCollisionDispatcher.h>
#include <hkdynamics/Phantom/hkSimpleShapePhantom.h>
#include <hkdynamics/entity/hkRigidBody.h>
#include <hkdynamics/world/hkWorld.h>""",
    )
    put(
        "    return offset;\n}\n#endif",
        """    if (elapsed > 0.0f && length2>0.0f)
    {
        hkCharacterProxy* proxy = (hkCharacterProxy*)s_motion.owner->GethkObject();
        hkShapePhantom* shape = proxy ? proxy->getShapePhantom() : 0;
        if (!shape || !shape->getWorld() || shape->getType()!=HK_PHANTOM_SIMPLE_SHAPE)
            return offset;
        hkSimpleShapePhantom* phantom = (hkSimpleShapePhantom*)shape;
        hkCollisionInput query=*shape->getWorld()->getCollisionInput();
        extern FILE* wallTrace;
        extern int testFrame;
        query.setTolerance(proxy->m_keepDistance);
        const hkCollidable* body=shape->getCollidable();
        hkAllCdPointCollector collector;
        const hkArray<hkSimpleShapePhantom::hkCollisionDetail>& details=phantom->getCollisionDetails();
        if (wallTrace) fprintf(wallTrace,"\\n%d %.5f %.5f %.4f %.4f %d",testFrame,offset.x,offset.y,
                    proxy->m_keepDistance,proxy->m_maxSlopeCosine,details.getSize());
        for (int i=0;i<details.getSize();i++)
        {
            const hkCollidable* other=details[i].m_collidable;
            hkRigidBody* rigid=other ? hkGetRigidBody(other):0;
            if (wallTrace) fprintf(wallTrace," %d",rigid ? (int)rigid->getMotionType():-1);
            if (!rigid || (rigid->getMotionType()<hkMotion::MOTION_KEYFRAMED) || !other->getShape())
                continue;
            hkCollisionDispatcher::GetClosestPointsFunc findPoints=
                query.m_dispatcher->getGetClosestPointsFunc(
                body->getShape()->getType(),other->getShape()->getType());
            if (findPoints)
                findPoints(*body,*other,query,collector);
        }
        const hkArray<hkRootCdPoint>& hits=collector.getHits();
        const float travel2 = offset.x*offset.x + offset.y*offset.y;
        for (int j=0;j<hits.getSize();j++)
        {
            const hkContactPoint& contact=hits[j].m_contact;
            const hkVector4& n=contact.getSeparatingNormal();
            if (wallTrace) fprintf(wallTrace," | %.4f %.4f %.4f %.4f",n(0),n(1),n(2),contact.getDistance());
            float mag=n(0)*n(0)+n(1)*n(1);
            if (mag<0.5f || contact.getDistance() > proxy->m_keepDistance)
                continue;
            float correction=-(n(0)*offset.x+n(1)*offset.y);
            // Ignore a glancing contact when most travel is along its surface.
            if (correction>0.0f && correction*correction*2.0f>travel2)
            {
                offset.x+=n(0)*correction/mag;
                offset.y+=n(1)*correction/mag;
            }
        }
        if (wallTrace) fflush(wallTrace);
    }
    return offset;
}
#endif""",
    )
    (out / "MobileObject.cpp").write_bytes(body.encode("latin1"))
    overlays.append(mobile)
if os.environ.get("VIBQA_ANIM_TRACE") == "1":
    process = root / "src/Oblivion/AI/HighProcess.cpp"
    body = "#include <stdio.h>\n" + process.read_text(encoding="latin1")
    anchor = "                anim->GetDelta(&velocity, apRef, false, 1);"
    put(
        anchor,
        anchor
        + r"""
            extern FILE* rootTrace;
            extern int testFrame;
            if (rootTrace && pPlayer && apRef == pPlayer)
            {
                Animation* body = pPlayer->GetAnimation(false);
                Animation* arms = pPlayer->GetAnimation(true);
                BSAnimGroupSequence* active = anim->GetCurrentSequence(AGS_LOWER_BODY);
                const NiPoint3 pos = apRef->GetData()->Location;
                fprintf(rootTrace,"%d,%.9f,%d,%d,%u,%d,%d,%d,%s,%d,%d,%.7f,%.7f,%.7f,%.6f,%.6f,%.6f\n",
                    testFrame,frameTime,int(pPlayer->Is3rdPerson()),int(GetWeaponDrawn()),unsigned(sMoveMode),
                    int(anim == arms),body ? int(body->GetGroup(AGS_LOWER_BODY)) : -1,
                    arms ? int(arms->GetGroup(AGS_LOWER_BODY)) : -1,
                    active ? active->GetName() : "-",active ? int(active->GetState()) : -1,
                    active && active->GetAnimGroup() ? int(active->GetAnimGroup()->GetBlendFrames()) : -1,
                    velocity.x,velocity.y,velocity.z,pos.x,pos.y,pos.z);
                fflush(rootTrace);
            }""",
    )
    (out / process.name).write_bytes(body.encode("latin1"))
    overlays.append(process)
original = b.Unit.args


def args(self, cl):
    a = original(self, cl)
    if Path(self.src) in overlays:
        a[-1:] = ["/I" + str(Path(self.src).parent), str(out / Path(self.src).name)]
    return a


b.Unit.args = args
old = b.Unit.key
b.Unit.key = lambda self: (
    old(self)
    + ("diag" + str((out / Path(self.src).name).stat().st_mtime_ns) if Path(self.src) in overlays else "")
)
b.main()
