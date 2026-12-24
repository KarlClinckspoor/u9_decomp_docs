# Rebuilds the scheduler tracer (no compiler file is touched or copied).
cd "$(dirname "$0")" && i686-w64-mingw32-gcc -O1 -w -static-libgcc -o sched.exe sched.c && i686-w64-mingw32-gcc -O1 -w -DDLL -shared -static-libgcc -o sched.dll sched.c && echo built
