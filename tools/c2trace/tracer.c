/* Stand-in for C2.EXE: runs C2R.EXE (the real one) as a debuggee and logs register allocation. */
#include <windows.h>
#include <stdio.h>
#include <string.h>
static HANDLE P; static FILE *O;
static DWORD rd(DWORD a){DWORD v=0,n; ReadProcessMemory(P,(void*)a,&v,4,&n); return v;}
static int rb(DWORD a){BYTE v=0;DWORD n; ReadProcessMemory(P,(void*)a,&v,1,&n); return v;}
static DWORD bp[]={0x41b8fb,0x417300,0x414a64,0x42a90e,0x435f38,0x40f5c7,0x40f5f5,0}; static BYTE old[8];
static void put(DWORD a,BYTE b){DWORD n; WriteProcessMemory(P,(void*)a,&b,1,&n); FlushInstructionCache(P,(void*)a,1);}
static char *rn[]={"-","eax","ecx","edx","ebx","esp","ebp","esi","edi"};
static char *nm(int r){static char b[4][12];static int k; if(r>=0&&r<9)return rn[r]; k=(k+1)&3; sprintf(b[k],"r%d",r); return b[k];}
static void bits(DWORD s){ /* set: [0] -> node {?,next,bits}; node layout printed raw on first use */
  DWORD n=rd(s); int i; 
  while(n){DWORD base=rd(n),w=rd(n+8); for(i=0;i<32;i++) if(w>>i&1) fprintf(O," %s",nm(base+i)); n=rd(n+4);} }
static void sym(DWORD s){int i; BYTE b[0x50]; DWORD n; ReadProcessMemory(P,(void*)s,b,0x50,&n);
  fprintf(O," sym=%06x",s); if(getenv("C2RAW")) for(i=0;i<0x50;i+=4) fprintf(O," %x",*(DWORD*)(b+i)); }
static void lr(DWORD l){fprintf(O," lr%-3d prio=%-6d save=%-5d tie=%d refs=%d",rd(l+0x1c),rd(l+0xc),rd(l+0x3c),rd(l+0x40),rd(l+0x24));sym(rd(l));}
static void hit(DWORD a,CONTEXT*c){DWORD l,p; int i,cl;
  if(a==0x414a64) fprintf(O,"FUNC\n");
  if(a==0x42a90e) fprintf(O,"RESET\n");
  if(a==0x435f38) fprintf(O,"TEMP %s from %06x ro=%s want=%s\n",nm(c->Ecx),rd(c->Esp),nm(rd(rd(0x491120))),rd(c->Edx+0x2c)?nm(rd(rd(c->Edx+0x2c)+0x1c)):"-");
  if(a==0x40f5c7){fprintf(O,"BLOCK phys:"); bits(c->Ebp);}
  if(a==0x40f5f5){fprintf(O," N=%d weight=%d refd:",c->Esi,c->Edi); for(l=c->Ebx,i=0;l&&i<99;i++,l=rd(l+0x14))fprintf(O," lr%d*%d",rd(l+0x1c),rd(l+0x18));
    fprintf(O," live:"); for(l=c->Ecx,i=0;l&&i<99;i++,l=rd(l+0x14))fprintf(O," lr%d%s*%d",rd(l+0x1c),(rb(l+6)&0x10)?"+":"-",rd(l+0x18)); fprintf(O,"\n");}
  if(a==0x417300){l=rd(0x4910d4); fprintf(O,"LIST class %d\n",c->Ebx); for(i=0;l&&i<500;i++,l=rd(l+0x14)){fprintf(O,"  ");lr(l);fprintf(O," allowed:");bits(rd(l+0x20));fprintf(O,"\n");}}
  if(a==0x41b8fb){l=rd(c->Esp+0x10); cl=c->Ebx; fprintf(O,"PICK %-3s",nm(c->Edi)); lr(l); fprintf(O," allowed:");bits(rd(l+0x20)); fprintf(O," score:");
    p=rd(0x4931d0+cl*4); for(i=0;(a=rd(p+i*4))!=0&&i<9;i++) fprintf(O," %s=%d",nm(a),rd(0x4931d8+a*4));
    fprintf(O," wants:"); for(p=rd(l+0x34);p;p=rd(p)) fprintf(O," %s*%d",nm(rd(rd(p+4)+0x1c)),rd(p+8)); fprintf(O,"\n");}
}
int main(void){
  char self[300],cmd[8000],*a; STARTUPINFO si; PROCESS_INFORMATION pi; DEBUG_EVENT e; DWORD code=1,cont; int i,first=1; DWORD step=0;
  GetModuleFileName(0,self,300); strcpy(strrchr(self,'\\')+1,"C2R.EXE");
  a=GetCommandLine(); if(*a=='"'){a=strchr(a+1,'"')+1;} else while(*a&&*a!=' ')a++;
  sprintf(cmd,"\"%s\"%s",self,a);
  O=fopen(getenv("C2LOG")?getenv("C2LOG"):"c2.log","w"); fprintf(O,"CMD %s\n",a);
  memset(&si,0,sizeof si); si.cb=sizeof si;
  { /* keep CL's inherited handle table */ STARTUPINFO me; GetStartupInfo(&me); si.cbReserved2=me.cbReserved2; si.lpReserved2=me.lpReserved2; si.dwFlags=me.dwFlags; si.hStdInput=me.hStdInput; si.hStdOutput=me.hStdOutput; si.hStdError=me.hStdError; }
  if(!CreateProcess(self,cmd,0,0,1,DEBUG_ONLY_THIS_PROCESS,0,0,&si,&pi)){fprintf(O,"spawn failed %d\n",GetLastError());return 3;}
  P=pi.hProcess;
  for(;;){ if(!WaitForDebugEvent(&e,INFINITE))break; cont=DBG_CONTINUE;
    if(e.dwDebugEventCode==EXCEPTION_DEBUG_EVENT){ DWORD x=e.u.Exception.ExceptionRecord.ExceptionCode, at=(DWORD)e.u.Exception.ExceptionRecord.ExceptionAddress; CONTEXT c; HANDLE t=pi.hThread;
      c.ContextFlags=CONTEXT_FULL;
      if(x==EXCEPTION_BREAKPOINT){ for(i=0;bp[i];i++) if(bp[i]==at)break;
        if(bp[i]){GetThreadContext(t,&c); hit(at,&c); put(at,old[i]); c.Eip=at; c.EFlags|=0x100; SetThreadContext(t,&c); step=at;}
        else if(first){first=0; for(i=0;bp[i];i++){old[i]=(BYTE)rb(bp[i]); put(bp[i],0xcc);} }
      } else if(x==EXCEPTION_SINGLE_STEP&&step){put(step,0xcc);step=0;}
      else cont=DBG_EXCEPTION_NOT_HANDLED; }
    else if(e.dwDebugEventCode==EXIT_PROCESS_DEBUG_EVENT){code=e.u.ExitProcess.dwExitCode; ContinueDebugEvent(e.dwProcessId,e.dwThreadId,cont); break;}
    ContinueDebugEvent(e.dwProcessId,e.dwThreadId,cont);
  }
  fclose(O); return code; }
