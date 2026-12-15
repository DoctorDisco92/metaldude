// Minimal VST 2.4 binary interface, written from the public ABI layout.
// No Steinberg SDK code is used or required.
// SPDX-License-Identifier: MIT
#pragma once

typedef __INT32_TYPE__  i32;
typedef __INTPTR_TYPE__ iptr;

struct AEffect;
typedef iptr  (*HostCallback)(AEffect*, i32 opcode, i32 index, iptr value, void* ptr, float opt);
typedef iptr  (*DispatcherProc)(AEffect*, i32 opcode, i32 index, iptr value, void* ptr, float opt);
typedef void  (*ProcessProc)(AEffect*, float** inputs, float** outputs, i32 frames);
typedef void  (*ProcessDoubleProc)(AEffect*, double** inputs, double** outputs, i32 frames);
typedef void  (*SetParameterProc)(AEffect*, i32 index, float value);
typedef float (*GetParameterProc)(AEffect*, i32 index);

struct AEffect
{
    i32              magic;            // 'VstP'
    DispatcherProc   dispatcher;
    ProcessProc      process;          // deprecated accumulating process
    SetParameterProc setParameter;
    GetParameterProc getParameter;
    i32              numPrograms;
    i32              numParams;
    i32              numInputs;
    i32              numOutputs;
    i32              flags;
    iptr             resvd1;
    iptr             resvd2;
    i32              initialDelay;
    i32              realQualities;
    i32              offQualities;
    float            ioRatio;
    void*            object;
    void*            user;
    i32              uniqueID;
    i32              version;
    ProcessProc      processReplacing;
    ProcessDoubleProc processDoubleReplacing;
    char             future[56];
};

struct VstPinProperties
{
    char label[64];
    i32  flags;
    i32  arrangementType;
    char shortLabel[8];
    char future[48];
};

enum
{
    kEffectMagic        = 0x56737450,  // 'VstP'
    effFlagsCanReplacing = 1 << 4,

    effOpen = 0, effClose = 1, effSetProgram = 2, effGetProgram = 3,
    effSetProgramName = 4, effGetProgramName = 5, effGetParamLabel = 6,
    effGetParamDisplay = 7, effGetParamName = 8, effSetSampleRate = 10,
    effSetBlockSize = 11, effMainsChanged = 12, effEditGetRect = 13,
    effProcessEvents = 25, effCanBeAutomated = 26, effString2Parameter = 27,
    effGetProgramNameIndexed = 29, effGetInputProperties = 33,
    effGetOutputProperties = 34, effGetPlugCategory = 35, effSetBypass = 44,
    effGetEffectName = 45, effGetVendorString = 47, effGetProductString = 48,
    effGetVendorVersion = 49, effCanDo = 51, effGetTailSize = 52,
    effGetVstVersion = 58, effStartProcess = 71, effStopProcess = 72,

    kPlugCategEffect = 1,
    kVstPinIsActive = 1, kVstPinIsStereo = 2
};
