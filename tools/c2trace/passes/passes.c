/* Stand-in for C2.EXE (CL option /B2): runs the real one (env C2REAL) as a debuggee and logs the breakpoints of env C2BPS
   (sorted hex addresses, separated by commas) to C2LOG. Built and used by ../passes.py; what each address prints is in hit(). */
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
static HANDLE P; static FILE *O;
static DWORD rd(DWORD a){DWORD v=0,n; ReadProcessMemory(P,(void*)a,&v,4,&n); return v;}
static int rb(DWORD a){BYTE v=0;DWORD n; ReadProcessMemory(P,(void*)a,&v,1,&n); return v;}
static DWORD bp[20000]; static BYTE old[20000]; static int N; static int CNT[20000];
static void put(DWORD a,BYTE b){DWORD n; WriteProcessMemory(P,(void*)a,&b,1,&n); FlushInstructionCache(P,(void*)a,1);}
static int find(DWORD a){int l=0,h=N-1,m; while(l<=h){m=(l+h)/2; if(bp[m]==a)return m; if(bp[m]<a)l=m+1; else h=m-1;} return -1;}
static int rw(DWORD a){WORD v=0;DWORD n; ReadProcessMemory(P,(void*)a,&v,2,&n); return v;}
static char *rn[]={"-","eax","ecx","edx","ebx","esp","ebp","esi","edi"};
static char *nm(int r){static char b[4][12];static int k; if(r>=0&&r<9)return rn[r]; k=(k+1)&3; sprintf(b[k],"r%d",r); return b[k];}
static int line(DWORD t){int i,l; for(i=0;i<60&&t;i++){ if((l=rw(t+0x10))!=0) return l; t=rd(t+0xc);} return -1;}
static void bits(DWORD s){ DWORD n=rd(s); int i; while(n){DWORD base=rd(n),w=rd(n+8); for(i=0;i<32;i++) if(w>>i&1) fprintf(O," %s",nm(base+i)); n=rd(n+4);} }
static void sym(DWORD s){ fprintf(O," sym=%06x",s); }
static void lr(DWORD l){fprintf(O," lr%-3d prio=%-6d save=%-5d tie=%d refs=%d",rd(l+0x1c),rd(l+0xc),rd(l+0x3c),rd(l+0x40),rd(l+0x24));sym(rd(l));}
static void list(char*h){DWORD l=rd(0x4910d4); int i; fprintf(O,"%s\n",h); for(i=0;l&&i<500;i++,l=rd(l+0x14)){fprintf(O,"  ");lr(l);fprintf(O," allowed:");bits(rd(l+0x20));fprintf(O,"\n");}}
/* names (type, member) that hang on a candidate's symbol record */
static void nam(DWORD s){DWORD r=rd(s+4),n,q; int i,k; BYTE b[0x60],z[40]; if(!r)return; if(!ReadProcessMemory(P,(void*)r,b,0x60,&n))return;
  for(i=0;i<0x60;i+=4){q=*(DWORD*)(b+i); if(q<0x10000)continue; memset(z,0,40); if(!ReadProcessMemory(P,(void*)q,z,39,&n))continue; for(k=0;k<39&&z[k]>='0'&&z[k]<='z';k++); if(k>0&&z[k]==0)fprintf(O," N%x=%s",i,z);} }
/* the blocks of the function: L<label>(<jumps to it>): source lines, c = call, J-> / jcc-> <label> */
static void lay(DWORD f){ DWORD b=rd(f+8),t=rd(rd(b)+0x1c),e=rd(rd(b+4)+0x20); int l,pl=-9;
  for(;t;t=rd(t)){ int k=rb(t+8);
    if(k==0x19){ int r=0; DWORD q=rd(t+0x1c); while(q&&r<999){r++;q=rd(q);} fprintf(O,"\n   L%06x(%d):",t,r); pl=-9; }
    else if(k==0x10||k==0xf||k==0xe){ DWORD o=rd(t+0x18); if(rb(o+8)==4) fprintf(O," %s->%06x",rd(t+0x20)?"jcc":"J",rd(rd(o+0x14)+0x32)); else fprintf(O," k%x",k); }
    else { l=rw(t+0x10); if(l&&l!=pl){fprintf(O," %d",l); pl=l;} if(k==0xd)fprintf(O,"c"); }
    if(t==e)break; } fprintf(O,"\n"); }
static int NC;
static int hit(DWORD a,CONTEXT*c,int i){ int k; DWORD l,p;
  switch(a){
  case 0x414a64: fprintf(O,"FUNC\n"); break;
  /* ---- merge: equal endings (446590 compares two endings backwards) and jumps to jumps */
  case 0x42d2aa: fprintf(O,"PASS from %06x\n",rd(c->Esp)); break;
  case 0x4363c0: l=rd(rd(rd(c->Ecx+0x18)+0x14)+0x32); fprintf(O,"  jmp line %d kind-before %x | label %06x, before it line %d kind %x op %x\n",line(c->Ecx),rb(rd(c->Ecx+0xc)+8),l,line(rd(l+0xc)),rb(rd(l+0xc)+8),rd(rd(l+0xc)+4)); break;
  case 0x436472: fprintf(O,"     MERGE %d tuples\n",c->Eax); break;
  case 0x432f03: fprintf(O,"  LABEL %06x, before it line %d\n",c->Ecx,line(rd(c->Ecx+0xc))); break;
  case 0x446590: fprintf(O,"     pair %d -> %d",line(c->Ecx),line(c->Edx));
    if(getenv("C2V")) for(k=0;k<2;k++){ DWORD t=k?c->Edx:c->Ecx; fprintf(O," %c:",k?'B':'A'); for(i=0;i<14&&t;i++,t=rd(t+0xc)) fprintf(O," %x/%x",rb(t+8),rd(t+4)); } break;
  case 0x4465d6: fprintf(O,"  common %d%s",rd(c->Esp+0x10),rd(c->Esp+0x10)?"":"\n"); break;
  case 0x44665c: fprintf(O,"  size %d%s\n",c->Ebx,(int)c->Ebx>(int)c->Eax?" MERGED":""); break;
  /* ---- slots: stack slots */
  case 0x43f93b: fprintf(O,"SLOTS\n"); NC=0; break;
  case 0x440cbd: l=c->Ecx; p=rd(l); fprintf(O,"C%d idx=%d size=%d w=%d fl=%x off=%x sym=%x\n",++NC,rd(l+0x38),rd(l+0x20),rd(l+0x34),rd(l+4),rd(p+0x28),rd(p+8)); break;
  case 0x440d4f: fprintf(O,"   -> join %d\n",c->Edi); break;
  case 0x440dfa: fprintf(O,"   -> new %d\n",rd(0x4910c0)); break;
  case 0x43fcc6: case 0x43f9f1: { int n=rd(0x4910c0); DWORD t=rd(0x4910b8); fprintf(O,a==0x43fcc6?"BEFORE\n":"AFTER\n"); for(k=0;k<n;k++,t+=20) fprintf(O,"  %d: set=%x size=%d w=%d d=%d\n",k,rd(t),rd(t+8),rd(t+12),rd(t+8)?rd(t+12)*1000/rd(t+8):0); } break;
  /* ---- numbers: candidate numbers taken and given back */
  case 0x40ebee: fprintf(O,"ALLOC %d line=%d ret=%x",rd(c->Esi+0x1c),rd(0x48e004),rd(c->Esp+8)); sym(c->Edi); nam(c->Edi); fprintf(O,"\n"); break;
  case 0x40ece7: fprintf(O,"FREE %d line=%d ret=%x",c->Edx,rd(0x48e004),rd(c->Esp+8)); sym(rd(c->Esi)); fprintf(O,"\n"); break;
  /* ---- split: candidates without a register, cut into pieces; round robin for the pieces */
  case 0x417300: k=c->Ebx; { char h[40]; sprintf(h,"LIST class %d",k); list(h); } break;
  case 0x416fe7: list("RELIST"); break;
  case 0x4171fd: l=c->Esi; fprintf(O,"TRY "); lr(l); fprintf(O," allowed:"); bits(rd(l+0x20)); fprintf(O,"\n"); break;
  case 0x41b8fb: l=rd(c->Esp+0x10); fprintf(O,"PICK %-3s",nm(c->Edi)); lr(l); fprintf(O," allowed:"); bits(rd(l+0x20)); fprintf(O,"\n"); break;
  case 0x42a90e: fprintf(O,"RESET\n"); break;
  case 0x435c37: fprintf(O,"ASK line=%d op=%x ",rd(0x48e004),rd(c->Edx+4)); sym(rd(c->Ecx+0x18)); fprintf(O,"\n"); break;
  case 0x435e2a: fprintf(O,"  SKIP %s used=%06x conf:",nm(c->Edi),rd(c->Edi*4+0x491180)); bits(rd(c->Edi*4+0x491140)); fprintf(O," want:"); bits(c->Ebx); fprintf(O,"\n"); break;
  case 0x435f38: fprintf(O,"  TEMP %s from %06x ro=%s want=%s\n",nm(c->Ecx),rd(c->Esp),nm(rd(rd(0x491120))),rd(c->Edx+0x2c)?nm(rd(rd(c->Edx+0x2c)+0x1c)):"-"); break;
  case 0x42b701: fprintf(O,"RRBLOCK\n"); break;
  case 0x42b620: fprintf(O,"RR line=%d op=%x -> %s\n",rd(0x48e004),rd(c->Ebp+4),nm(c->Eax)); break;
  case 0x42b6ad: fprintf(O,"   USE %s kind=%d",nm(rd(c->Esp)),rb(c->Edx+8)); sym(rd(c->Edx+0x18)); fprintf(O,"\n"); break;
  /* ---- layout: block order after each pass that can move blocks */
  default: if((a>=0x453400&&a<0x453800)||(a>=0x421e34&&a<0x421e66)){ fprintf(O,"LAYOUT at %06x",a); lay(c->Esi); }
  }
  return 1; }
int main(void){
  char self[300],cmd[8000],*a; STARTUPINFO si; PROCESS_INFORMATION pi; DEBUG_EVENT e; DWORD code=1,cont; int i,first=1; DWORD step=0;
  GetModuleFileName(0,self,300); strcpy(self,getenv("C2REAL"));
  a=GetCommandLine(); if(*a=='"'){a=strchr(a+1,'"')+1;} else while(*a&&*a!=' ')a++;
  sprintf(cmd,"\"%s\"%s",self,a);
  O=fopen(getenv("C2LOG")?getenv("C2LOG"):"c2.log","w"); fprintf(O,"CMD %s\n",a);
  memset(&si,0,sizeof si); si.cb=sizeof si;
  { /* keep CL's inherited handle table */ STARTUPINFO me; GetStartupInfo(&me); si.cbReserved2=me.cbReserved2; si.lpReserved2=me.lpReserved2; si.dwFlags=me.dwFlags; si.hStdInput=me.hStdInput; si.hStdOutput=me.hStdOutput; si.hStdError=me.hStdError; }
  if(!CreateProcess(self,cmd,0,0,1,DEBUG_ONLY_THIS_PROCESS,0,0,&si,&pi)){fprintf(O,"spawn failed %d\n",GetLastError());return 3;}
  P=pi.hProcess;
  {char*q=getenv("C2BPS"); while(q&&*q){ bp[N++]=strtoul(q,&q,16); if(*q==',')q++; }}
  for(;;){ if(!WaitForDebugEvent(&e,INFINITE))break; cont=DBG_CONTINUE;
    if(e.dwDebugEventCode==EXCEPTION_DEBUG_EVENT){ DWORD x=e.u.Exception.ExceptionRecord.ExceptionCode, at=(DWORD)e.u.Exception.ExceptionRecord.ExceptionAddress; CONTEXT c; HANDLE t=pi.hThread;
      c.ContextFlags=CONTEXT_FULL;
      if(x==EXCEPTION_BREAKPOINT){ i=find(at);
        if(i>=0){int k; GetThreadContext(t,&c); k=hit(at,&c,i); put(at,old[i]); c.Eip=at; if(k){c.EFlags|=0x100; step=at;} SetThreadContext(t,&c);}
        else if(first){first=0; for(i=0;i<N;i++){old[i]=(BYTE)rb(bp[i]); put(bp[i],0xcc);} }
      } else if(x==EXCEPTION_SINGLE_STEP&&step){put(step,0xcc);step=0;}
      else cont=DBG_EXCEPTION_NOT_HANDLED; }
    else if(e.dwDebugEventCode==EXIT_PROCESS_DEBUG_EVENT){code=e.u.ExitProcess.dwExitCode; ContinueDebugEvent(e.dwProcessId,e.dwThreadId,cont); break;}
    ContinueDebugEvent(e.dwProcessId,e.dwThreadId,cont);
  }
  fclose(O); return code; }
