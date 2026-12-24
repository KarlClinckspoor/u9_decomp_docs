/* Stand-in for C2.EXE (VC5 SP3, 11.00.7303): starts the real one, loads sched.dll into it, and the dll
   logs what the instruction scheduler does (int3 breakpoints handled inside the process: about normal speed).
   Only reads memory; the code generated is the same with and without it (sched.py --prove).
   Build: i686-w64-mingw32-gcc -O1 -w -o sched.exe sched.c; same with -DDLL -shared -o sched.dll     Used by sched.py through cl /B2. Real C2: env C2REAL.
   Log: S mode cpu ot            scheduler call (mode 1 = before register allocation, fp stack already assigned; 0 = after)
        B mode / N ... / E ...   one basic block: nodes in the order before scheduling, edges
        C cycle fpnow fpmax : seq,prio,earliest ..   ready list at the start of a cycle
        T seq pipe / W seq / X seq / L seq earliest cycle   why a candidate was passed over (see sched.py)
        P seq cycle slot         chosen;   F pred succ  an address or esp adjustment that made a swap legal
        M off ins                encoder: code offset of an instruction */
#include <windows.h>
#include <stdio.h>
#include <string.h>
#ifdef DLL
static FILE *O;
#define rd(a) (*(DWORD*)(a))
#define rw(a) (*(WORD*)(a))
#define rb(a) (*(BYTE*)(a))
static DWORD bp[]={0x414a64,0x42fdb2,0x40da8d,0x4317b9,0x431803,0x431814,0x43183b,0x431860,0x431870,0x43193f,0x431971,0x434597,0}; static BYTE old[16];
static void put(DWORD a,BYTE b){DWORD o; VirtualProtect((void*)a,1,PAGE_EXECUTE_READWRITE,&o); *(BYTE*)a=b; VirtualProtect((void*)a,1,o,&o); FlushInstructionCache(GetCurrentProcess(),(void*)a,1);}
#define SEQ(n) rw((n)+0x36)
static void ops(DWORD p){DWORD b[11],n; int i; for(i=0;p>0x10000&&i<10;i++){ memcpy(b,(void*)p,44);
    fprintf(O," %x:%x:%x:%x:%d:%x",b[2]&0xff,b[1],b[5],b[6],(int)b[3],b[2]>>16&0xf000); p=b[0];} }
static void block(DWORD g){DWORD s=rd(g),e=rd(g+4),n,x; int k,i;
  {DWORD p=rd(0x493220); fprintf(O,"B %d %x %x\n",rd(0x49321c),rd(p+4),rd(rd(p+12)+4));};
  for(n=s,i=0;n&&i<4000;i++,n=rd(n)){ BYTE *b=(BYTE*)n; DWORD ins[8]={0}; x=*(DWORD*)(b+0x1c); if(x)memcpy(ins,(void*)x,32);
    fprintf(O,"N %d %x opc=%x fl=%x ty=%x lat=%d nf=%x npred=%d soft=%d nsucc=%d h=%d prio=%d src:",*(WORD*)(b+0x36),x,ins[1],ins[2]&0xffff,ins[2]>>16,b[0x38],b[0x39],*(WORD*)(b+0x20),*(WORD*)(b+0x24),*(WORD*)(b+0x22),*(WORD*)(b+0x34),*(DWORD*)(b+0x2c));
    if(x){ops(ins[6]); fprintf(O," dst:"); ops(ins[7]);} fprintf(O,"\n");
    for(x=*(DWORD*)(b+0xc),k=0;x&&k<2000;k++,x=rd(x)) fprintf(O,"E %d %d %x %d %x\n",*(WORD*)(b+0x36),SEQ(rd(x+0xc)),rd(x+0x10),rw(x+0x14),rb(x+0x16));
    if(n==e)break; } }
static void hit(DWORD a,CONTEXT*c){DWORD l; int i;

  switch(a){
  case 0x434597: fprintf(O,"M %x %x %x\n",c->Ebp,c->Ebx,rd(c->Ebx+4)); break;
  case 0x414a64: fprintf(O,"FUNC\n"); break;
  case 0x42fdb2: fprintf(O,"S %d %d %d %x\n",rd(0x49321c),rw(0x49309c),rd(0x48fb60),c->Esi); break;
  case 0x40da8d: block(rd(0x49322c)); break;
  case 0x4317b9: fprintf(O,"C %d %d %d :",c->Edi,(short)rw(0x49306c),(short)rw(0x49306e)); for(l=rd(0x493134),i=0;l&&i<500;i++,l=rd(l+0x10)) fprintf(O," %d,%d,%d",SEQ(l),rd(l+0x2c),rd(l+0x30)); fprintf(O,"\n"); break;
  case 0x431803: if((int)c->Ebx<0) fprintf(O,"T %d\n",SEQ(c->Esi)); break;
  case 0x431814: if(c->Eax) fprintf(O,"W %d\n",SEQ(c->Esi)); break;
  case 0x43183b: if(c->Eax) fprintf(O,"X %d\n",SEQ(c->Esi)); break;
  case 0x431860: if(c->Ecx>c->Eax) fprintf(O,"L %d %d %d\n",SEQ(c->Esi),c->Ecx,c->Eax); break;
  case 0x431870: fprintf(O,"P %d %d %d\n",SEQ(c->Esi),rd(c->Esp+0x18),rd(c->Esp+0x10)); break;
  case 0x43193f: case 0x431971: l=a==0x431971?c->Eax:c->Ecx; fprintf(O,"F %d %d\n",SEQ(rd(l+8)),SEQ(rd(l+12))); break;
  } }
static LONG CALLBACK veh(EXCEPTION_POINTERS *e){ static DWORD step; DWORD x=e->ExceptionRecord->ExceptionCode; CONTEXT *c=e->ContextRecord; int i;
  if(x==EXCEPTION_BREAKPOINT){ DWORD at=(DWORD)e->ExceptionRecord->ExceptionAddress; for(i=0;bp[i];i++) if(bp[i]==at)break; if(!bp[i])return EXCEPTION_CONTINUE_SEARCH;
    hit(at,c); put(at,old[i]); c->Eip=at; c->EFlags|=0x100; step=at; return EXCEPTION_CONTINUE_EXECUTION; }
  if(x==EXCEPTION_SINGLE_STEP&&step){ put(step,0xcc); step=0; c->EFlags&=~0x100; return EXCEPTION_CONTINUE_EXECUTION; }
  return EXCEPTION_CONTINUE_SEARCH; }
BOOL WINAPI DllMain(HINSTANCE h,DWORD why,void*r){ int i;
  if(why==DLL_PROCESS_ATTACH){ O=fopen(getenv("C2LOG")?getenv("C2LOG"):"c2.log","w"); if(!O)return FALSE; setvbuf(O,0,_IOFBF,1<<16); AddVectoredExceptionHandler(1,veh); for(i=0;bp[i];i++){old[i]=rb(bp[i]); put(bp[i],0xcc);} }
  if(why==DLL_PROCESS_DETACH&&O){fclose(O);O=0;} return TRUE; }
#else
int main(void){
  char self[400],dll[400],cmd[8000],*a; STARTUPINFO si; PROCESS_INFORMATION pi; DWORD code=1; void*m; HANDLE t;
  if(!getenv("C2REAL"))return 3; strcpy(self,getenv("C2REAL")); GetModuleFileName(0,dll,400); strcpy(strrchr(dll,'\\')+1,"sched.dll");
  a=GetCommandLine(); if(*a=='"'){a=strchr(a+1,'"')+1;} else while(*a&&*a!=' ')a++;
  sprintf(cmd,"\"%s\"%s",self,a); memset(&si,0,sizeof si); si.cb=sizeof si;
  { STARTUPINFO me; GetStartupInfo(&me); si.cbReserved2=me.cbReserved2; si.lpReserved2=me.lpReserved2; si.dwFlags=me.dwFlags; si.hStdInput=me.hStdInput; si.hStdOutput=me.hStdOutput; si.hStdError=me.hStdError; }
  if(!CreateProcess(self,cmd,0,0,1,CREATE_SUSPENDED,0,0,&si,&pi)) return 3;
  m=VirtualAllocEx(pi.hProcess,0,4096,MEM_COMMIT|MEM_RESERVE,PAGE_READWRITE); WriteProcessMemory(pi.hProcess,m,dll,strlen(dll)+1,0);
  t=CreateRemoteThread(pi.hProcess,0,0,(LPTHREAD_START_ROUTINE)GetProcAddress(GetModuleHandle("kernel32"),"LoadLibraryA"),m,0,0);
  WaitForSingleObject(t,INFINITE); GetExitCodeThread(t,&code); if(!code){TerminateProcess(pi.hProcess,9);return 9;}
  ResumeThread(pi.hThread); WaitForSingleObject(pi.hProcess,INFINITE); GetExitCodeProcess(pi.hProcess,&code); return code; }
#endif
