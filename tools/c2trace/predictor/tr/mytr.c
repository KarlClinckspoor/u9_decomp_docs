/* mytr.c: C2 stand-in for CL /B2. Copies IL files (prefix from MSC_CMD_FLAGS -il) to $C2IL (if set),
   then runs $C2REAL (real C2) with the same environment, under a debugger if $C2BP is set.
   C2BP = list addr:act ; act r = regs+8 stack dwords ; m = regs + 12 dwords at each of eax,ebx,ecx,edx,esi,edi ;
   s = 12 dwords at esp ; c = count. Log: $C2OUT\dbg.log */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static HANDLE P; static FILE *O;
#define MAXB 8192
static DWORD bp[MAXB]; static char act[MAXB]; static BYTE old[MAXB]; static long cnt[MAXB]; static int nb; static long lim;
static DWORD rd(DWORD a){DWORD v=0;SIZE_T n; ReadProcessMemory(P,(void*)a,&v,4,&n); return v;}
static void put(DWORD a,BYTE b){SIZE_T n; WriteProcessMemory(P,(void*)a,&b,1,&n); FlushInstructionCache(P,(void*)a,1);}
static void dw(const char*nm,DWORD p,int k){int i; fprintf(O," %s@%lx:",nm,p); for(i=0;i<k;i++) fprintf(O," %lx",rd(p+4*i));}
static int find(DWORD a){int i; for(i=0;i<nb;i++) if(bp[i]==a) return i; return nb;}
static void hit(int i,CONTEXT*c){ DWORD a=bp[i]; cnt[i]++; if(lim&&cnt[i]>lim) return;
  if(act[i]=='c') return;
  if(act[i]=='H'){ DWORD n=c->Ecx,l; int k=0; fprintf(O,"E4 %lx %d %lx %lx L",n,rd(n+8)&0xff,rd(n+4)&0xffff,rd(n+0x24)); if((rd(n+8)&0xff)>=11) for(l=rd(n+0x18);l&&k<64;l=rd(l),k++) fprintf(O," %lx:%lx",l,rd(l+0xc)); fprintf(O,"\n"); return; }
  if(act[i]=='h'){ fprintf(O,"R4 %lx\n",c->Eax); return; }
  if(act[i]=='K'){ fprintf(O,"E3 %lx\n",c->Ecx); return; }
  if(act[i]=='k'){ fprintf(O,"R3 %lx\n",c->Eax); return; }
  if(act[i]=='C'){ fprintf(O,"C %lx %lx %lx %lx %lx\n",c->Ecx,c->Edx,rd(c->Ecx+0xc),rd(c->Edx+0xc),rd(c->Esp)); return; }
  if(act[i]=='B'){ fprintf(O,"B %lx %lx %lx\n",a,c->Ecx,rd(c->Ecx+0xc)); return; }
  if(act[i]=='F'){ fprintf(O,"F\n"); return; }
  if(act[i]=='q'){ fprintf(O,"%lx %lx %lx %lx\n",a,c->Ecx,c->Edx,rd(c->Esp)); return; }
  fprintf(O,"HIT %06lx eax=%lx ebx=%lx ecx=%lx edx=%lx esi=%lx edi=%lx ebp=%lx esp=%lx",a,c->Eax,c->Ebx,c->Ecx,c->Edx,c->Esi,c->Edi,c->Ebp,c->Esp);
  dw("stk",c->Esp,act[i]=='s'?24:8);
  if(act[i]=='m'){ dw("eax",c->Eax,12);dw("ebx",c->Ebx,12);dw("ecx",c->Ecx,12);dw("edx",c->Edx,12);dw("esi",c->Esi,12);dw("edi",c->Edi,12);dw("ebp",c->Ebp,12);}
  fprintf(O,"\n"); }
static void copyil(void){ char fl[4000],*p,pre[400],dir[400],pat[500],dst[500],src[500],*o=getenv("C2IL"); WIN32_FIND_DATA fd; HANDLE h;
  if(!o||!GetEnvironmentVariable("MSC_CMD_FLAGS",fl,sizeof fl)) return; p=strstr(fl,"-il "); if(!p) return; sscanf(p+4,"%399s",pre);
  strcpy(dir,pre); *strrchr(dir,'\\')=0; sprintf(pat,"%s*",pre); h=FindFirstFile(pat,&fd); if(h==INVALID_HANDLE_VALUE) return;
  do{ sprintf(src,"%s\\%s",dir,fd.cFileName); sprintf(dst,"%s\\%s",o,fd.cFileName); CopyFile(src,dst,0);} while(FindNextFile(h,&fd)); FindClose(h); }
static DWORD wa; static int wset;
static void setw(HANDLE t){ CONTEXT c; c.ContextFlags=CONTEXT_DEBUG_REGISTERS; GetThreadContext(t,&c); c.Dr0=wa; c.Dr7=1|(1<<16)|(3<<18); fprintf(O,"SETW %d",SetThreadContext(t,&c)); c.Dr7=0; GetThreadContext(t,&c); fprintf(O," dr0=%lx dr7=%lx\n",c.Dr0,c.Dr7); }
int main(void){
  char self[300],cmd[8000],*a,*s,out[400],fn[500]; STARTUPINFO si; PROCESS_INFORMATION pi; DEBUG_EVENT e; DWORD code=1,cont,step=0; int i,first=1;
  strcpy(self,getenv("C2REAL")); copyil();
  a=GetCommandLine(); if(*a=='"'){a=strchr(a+1,'"')+1;} else while(*a&&*a!=' ')a++;
  sprintf(cmd,"\"%s\"%s",self,a);
  strcpy(out,getenv("C2OUT")?getenv("C2OUT"):"."); sprintf(fn,"%s\\dbg.log",out); O=fopen(fn,"w");
  wa=getenv("C2WATCH")?strtoul(getenv("C2WATCH"),0,16):0;
  lim=getenv("C2LIM")?atol(getenv("C2LIM")):0;
  s=getenv("C2BP"); while(s&&*s&&nb<MAXB){ char*end; bp[nb]=strtoul(s,&end,16); if(*end==':'){end++;act[nb]=*end++;}else act[nb]='c'; nb++; s=end; if(*s==',')s++; }
  if(getenv("C2BPF")){ FILE*f=fopen(getenv("C2BPF"),"r"); unsigned long x; while(nb<MAXB&&fscanf(f,"%lx",&x)==1){bp[nb]=x;act[nb++]='q';} fclose(f);} 
  memset(&si,0,sizeof si); si.cb=sizeof si;
  { STARTUPINFO me; GetStartupInfo(&me); si.cbReserved2=me.cbReserved2; si.lpReserved2=me.lpReserved2; si.dwFlags=me.dwFlags; si.hStdInput=me.hStdInput; si.hStdOutput=me.hStdOutput; si.hStdError=me.hStdError; }
  if(!CreateProcess(self,cmd,0,0,1,(nb||wa)?DEBUG_ONLY_THIS_PROCESS:0,0,0,&si,&pi)){fprintf(O,"spawn failed %lu\n",GetLastError());return 3;}
  P=pi.hProcess;
  if(!nb&&!wa){ WaitForSingleObject(P,INFINITE); GetExitCodeProcess(P,&code); fclose(O); return code; }
  for(;;){ if(!WaitForDebugEvent(&e,INFINITE))break; cont=DBG_CONTINUE;
    if(e.dwDebugEventCode==EXCEPTION_DEBUG_EVENT){ DWORD x=e.u.Exception.ExceptionRecord.ExceptionCode, at=(DWORD)e.u.Exception.ExceptionRecord.ExceptionAddress; CONTEXT c; HANDLE t=OpenThread(THREAD_ALL_ACCESS,0,e.dwThreadId);
      c.ContextFlags=CONTEXT_FULL;
      if(x==EXCEPTION_BREAKPOINT){ i=find(at);
        if(i<nb){GetThreadContext(t,&c); hit(i,&c); put(at,old[i]); c.Eip=at; c.EFlags|=0x100; SetThreadContext(t,&c); step=at;}
        else if(first){first=0; if(wa) setw(t); for(i=0;i<nb;i++){SIZE_T n; ReadProcessMemory(P,(void*)bp[i],&old[i],1,&n); put(bp[i],0xcc);} }
      } else if(x==EXCEPTION_SINGLE_STEP&&wa&&!step){ int k; GetThreadContext(t,&c); if(c.Dr6&1){ fprintf(O,"W %lx val=%lx eax=%lx ebx=%lx ecx=%lx edx=%lx esi=%lx edi=%lx ebp=%lx ret:",at,rd(wa),c.Eax,c.Ebx,c.Ecx,c.Edx,c.Esi,c.Edi,c.Ebp); for(k=0;k<60;k++){DWORD v=rd(c.Esp+4*k); if(v>0x401000&&v<0x48d000) fprintf(O," %lx",v);} fprintf(O,"\n"); c.Dr6=0; SetThreadContext(t,&c);} }
      else if(x==EXCEPTION_SINGLE_STEP&&step){put(step,0xcc);step=0; if(wa){ GetThreadContext(t,&c); if(c.Dr6&1){fprintf(O,"W(step) %lx val=%lx\n",at,rd(wa)); c.Dr6=0; SetThreadContext(t,&c);} } }
      else cont=DBG_EXCEPTION_NOT_HANDLED;
      CloseHandle(t); }
    else if(e.dwDebugEventCode==CREATE_PROCESS_DEBUG_EVENT&&wa){ setw(e.u.CreateProcessInfo.hThread); }
    else if(e.dwDebugEventCode==CREATE_THREAD_DEBUG_EVENT&&wa){ setw(e.u.CreateThread.hThread); }
    else if(e.dwDebugEventCode==EXIT_PROCESS_DEBUG_EVENT){code=e.u.ExitProcess.dwExitCode; ContinueDebugEvent(e.dwProcessId,e.dwThreadId,cont); break;}
    ContinueDebugEvent(e.dwProcessId,e.dwThreadId,cont);
  }
  for(i=0;i<nb;i++) if(cnt[i]) fprintf(O,"COUNT %06lx %ld\n",bp[i],cnt[i]);
  fclose(O); return code; }
