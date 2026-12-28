#!/usr/bin/env python3
"""
Build Android 4.4 KitKat (API 19, x86-32) native compatibility shims:
  - lib_out/libaaudio.so   (AAudio + AImage/AHardwareBuffer + ANativeWindow/ASensor + Bionic API 20-26 shims)
  - lib_out/libmediandk.so (AMediaCodec + AMediaFormat + AMEDIAFORMAT_KEY_* stubs)
Compiled with Android NDK 25.2 i686-linux-android19-clang using SysV DT_HASH
and verified directly against KitKat's actual /system/lib/*.so binaries!
"""
import os
import sys
import struct
import subprocess

PROJ = r"."
ABI = "armeabi-v7a" if ("--arm" in sys.argv or "--abi=armeabi-v7a" in sys.argv) else "x86"
NDK_ROOT = r"<ANDROID_NDK>/toolchains/llvm/prebuilt/<host>"
NDK_BIN = os.path.join(NDK_ROOT, "bin")
READELF = os.path.join(NDK_BIN, "llvm-readelf.exe")

if ABI == "armeabi-v7a":
    KK_SYS = os.path.join(NDK_ROOT, "sysroot", "usr", "lib", "arm-linux-androideabi", "19")
    LIB_OUT = os.path.join(PROJ, "lib_out_arm")
    CLANG = os.path.join(NDK_BIN, "armv7a-linux-androideabi26-clang.cmd")
else:
    KK_SYS = os.path.join(PROJ, "ics_syslib")
    LIB_OUT = os.path.join(PROJ, "lib_out")
    CLANG = os.path.join(NDK_BIN, "i686-linux-android26-clang.cmd")
os.makedirs(LIB_OUT, exist_ok=True)

LIBAAUDIO_C = r'''
#define _GNU_SOURCE
#undef _FORTIFY_SOURCE
#define _FORTIFY_SOURCE 0
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <pthread.h>
#include <dlfcn.h>
#include <time.h>
#include <wchar.h>
#include <wctype.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/select.h>
#include <sys/ioctl.h>
#include <net/if.h>
#include <ifaddrs.h>
#include <netinet/in.h>
#include <stdio.h>
#include <locale.h>
#include <stdarg.h>
#include <math.h>
#include <android/log.h>

/* =========================================================================
 * 1. KitKat stdio globals (stdin, stdout, stderr)
 *    Verified in KitKat ics_syslib/libc.so: __sF has st_size = 252 (3 * 84 B)
 * ========================================================================= */
extern char __sF[];
FILE *stdin  = 0;
FILE *stdout = 0;
FILE *stderr = 0;

/* IPv6 address constants (API 24+) */
const struct in6_addr in6addr_any = { { { 0,0,0,0, 0,0,0,0, 0,0,0,0, 0,0,0,0 } } };
const struct in6_addr in6addr_loopback = { { { 0,0,0,0, 0,0,0,0, 0,0,0,0, 0,0,0,1 } } };

/* =========================================================================
 * 2. Real CLOCK_MONOTONIC pthread_condvar emulation on KitKat!
 *    libaaudio.so appears BEFORE libc.so in libmonochrome.so's DT_NEEDED,
 *    so intercepting pthread_condattr_setclock / pthread_cond_init /
 *    pthread_cond_timedwait / pthread_cond_destroy gives genuine monotonic
 *    condvars via KitKat's pthread_cond_timedwait_monotonic_np().
 * ========================================================================= */
extern int pthread_cond_timedwait_monotonic_np(pthread_cond_t *cond,
                                               pthread_mutex_t *mutex,
                                               const struct timespec *abstime);

typedef int (*fn_condattr_setclock)(pthread_condattr_t *, clockid_t);
typedef int (*fn_cond_init)(pthread_cond_t *, const pthread_condattr_t *);
typedef int (*fn_cond_destroy)(pthread_cond_t *);
typedef int (*fn_cond_timedwait)(pthread_cond_t *, pthread_mutex_t *, const struct timespec *);

static fn_condattr_setclock real_condattr_setclock = NULL;
static fn_cond_init real_cond_init = NULL;
static fn_cond_destroy real_cond_destroy = NULL;
static fn_cond_timedwait real_cond_timedwait = NULL;
static pthread_once_t g_cond_fns_once = PTHREAD_ONCE_INIT;

#define MONO_TABLE_SIZE 8192
#define MONO_TABLE_MASK (MONO_TABLE_SIZE - 1)
static pthread_mutex_t g_mono_lock = PTHREAD_MUTEX_INITIALIZER;
static void *g_mono_conds[MONO_TABLE_SIZE];
static size_t g_mono_count = 0;
static const long ATTR_MONOTONIC_FLAG = 0x10000;

int pthread_condattr_setclock(pthread_condattr_t *attr, clockid_t clock_id);

static void init_real_cond_fns(void) {
    void *libc = dlopen("libc.so", RTLD_NOW);
    if (libc) {
        fn_condattr_setclock fn = (fn_condattr_setclock)dlsym(libc, "pthread_condattr_setclock");
        if (fn && (void *)fn != (void *)&pthread_condattr_setclock) {
            real_condattr_setclock = fn;
        }
        real_cond_init = (fn_cond_init)dlsym(libc, "pthread_cond_init");
        real_cond_destroy = (fn_cond_destroy)dlsym(libc, "pthread_cond_destroy");
        real_cond_timedwait = (fn_cond_timedwait)dlsym(libc, "pthread_cond_timedwait");
    }
}

static void ensure_real_cond_fns(void) {
    pthread_once(&g_cond_fns_once, init_real_cond_fns);
}

static size_t ptr_hash(void *p) {
    uintptr_t v = (uintptr_t)p;
    v ^= v >> 16;
    v *= 0x45d9f3bu;
    v ^= v >> 16;
    return (size_t)(v & MONO_TABLE_MASK);
}

static void mono_cond_add(void *c) {
    if (!c) return;
    pthread_mutex_lock(&g_mono_lock);
    size_t h = ptr_hash(c);
    for (size_t i = 0; i < MONO_TABLE_SIZE; i++) {
        size_t idx = (h + i) & MONO_TABLE_MASK;
        if (g_mono_conds[idx] == c) break;
        if (g_mono_conds[idx] == NULL) {
            /* Always preserve at least 1 NULL slot so open-addressing probes always terminate */
            if (g_mono_count < MONO_TABLE_SIZE - 1) {
                g_mono_conds[idx] = c;
                g_mono_count++;
            }
            break;
        }
    }
    pthread_mutex_unlock(&g_mono_lock);
}

/* Backward-shift deletion: maintains open-addressing invariant with ZERO tombstones! */
static void mono_cond_del(void *c) {
    if (!c) return;
    pthread_mutex_lock(&g_mono_lock);
    size_t h = ptr_hash(c);
    for (size_t i = 0; i < MONO_TABLE_SIZE; i++) {
        size_t idx = (h + i) & MONO_TABLE_MASK;
        if (g_mono_conds[idx] == NULL) break;
        if (g_mono_conds[idx] == c) {
            size_t hole = idx;
            size_t cur = (hole + 1) & MONO_TABLE_MASK;
            while (cur != idx && g_mono_conds[cur] != NULL) {
                size_t want = ptr_hash(g_mono_conds[cur]);
                /* Shift cur back into hole if hole lies cyclically in [want, cur) */
                size_t d_hole = (hole - want) & MONO_TABLE_MASK;
                size_t d_cur  = (cur  - want) & MONO_TABLE_MASK;
                if (d_hole < d_cur) {
                    g_mono_conds[hole] = g_mono_conds[cur];
                    hole = cur;
                }
                cur = (cur + 1) & MONO_TABLE_MASK;
            }
            g_mono_conds[hole] = NULL;
            if (g_mono_count > 0) g_mono_count--;
            break;
        }
    }
    pthread_mutex_unlock(&g_mono_lock);
}

static int mono_cond_has(void *c) {
    if (!c) return 0;
    int found = 0;
    pthread_mutex_lock(&g_mono_lock);
    size_t h = ptr_hash(c);
    for (size_t i = 0; i < MONO_TABLE_SIZE; i++) {
        size_t idx = (h + i) & MONO_TABLE_MASK;
        if (g_mono_conds[idx] == NULL) break;
        if (g_mono_conds[idx] == c) {
            found = 1;
            break;
        }
    }
    pthread_mutex_unlock(&g_mono_lock);
    return found;
}

int pthread_condattr_setclock(pthread_condattr_t *attr, clockid_t clock_id) {
    ensure_real_cond_fns();
    if (real_condattr_setclock) {
        return real_condattr_setclock(attr, clock_id);
    }
    if (!attr) return EINVAL;
    if (clock_id == CLOCK_MONOTONIC) {
        *attr = (pthread_condattr_t)(((long)(*attr)) | ATTR_MONOTONIC_FLAG);
        return 0;
    }
    if (clock_id == CLOCK_REALTIME) {
        *attr = (pthread_condattr_t)(((long)(*attr)) & ~ATTR_MONOTONIC_FLAG);
        return 0;
    }
    return EINVAL;
}

int pthread_cond_init(pthread_cond_t *cond, const pthread_condattr_t *attr) {
    ensure_real_cond_fns();
    if (real_condattr_setclock) {
        return real_cond_init ? real_cond_init(cond, attr) : 0;
    }
    if (attr && (((long)(*attr)) & ATTR_MONOTONIC_FLAG)) {
        pthread_condattr_t clean = (pthread_condattr_t)(((long)(*attr)) & ~ATTR_MONOTONIC_FLAG);
        int r = real_cond_init ? real_cond_init(cond, &clean) : 0;
        if (r == 0) mono_cond_add((void*)cond);
        return r;
    }
    mono_cond_del((void*)cond);
    return real_cond_init ? real_cond_init(cond, attr) : 0;
}

int pthread_cond_destroy(pthread_cond_t *cond) {
    ensure_real_cond_fns();
    if (real_condattr_setclock) {
        return real_cond_destroy ? real_cond_destroy(cond) : 0;
    }
    mono_cond_del((void*)cond);
    return real_cond_destroy ? real_cond_destroy(cond) : 0;
}

int pthread_cond_timedwait(pthread_cond_t *cond, pthread_mutex_t *mutex,
                           const struct timespec *abstime) {
    ensure_real_cond_fns();
    if (real_condattr_setclock) {
        return real_cond_timedwait ? real_cond_timedwait(cond, mutex, abstime) : EINVAL;
    }
    if (mono_cond_has((void*)cond)) {
        return pthread_cond_timedwait_monotonic_np(cond, mutex, abstime);
    }
    return real_cond_timedwait ? real_cond_timedwait(cond, mutex, abstime) : EINVAL;
}

#ifdef __i386__
#include <signal.h>
#include <ucontext.h>
#include <sys/mman.h>

typedef int (*real_sigaction_fn)(int, const struct sigaction *, struct sigaction *);
static real_sigaction_fn g_real_sigaction = NULL;
static volatile int g_sse_guard_active = 0;
static struct sigaction g_prev_segv_sa;

static void ics_x86_sse_align_handler(int sig, siginfo_t *si, void *uctx) {
    if (sig == SIGSEGV && si && si->si_code == 128 /* SI_KERNEL (#GP) */ && uctx) {
        ucontext_t *uc = (ucontext_t *)uctx;
        unsigned char *pc = (unsigned char *)(uintptr_t)uc->uc_mcontext.gregs[14 /* REG_EIP */];
        if (pc) {
            int patched = 0;
            uintptr_t page = ((uintptr_t)pc) & ~4095UL;
            size_t mp_len = (((uintptr_t)pc & 4095UL) > 4092UL) ? 8192 : 4096;
            /* Check 2-byte movaps (0F 28 / 0F 29) and 3-byte movdqa/movapd (66 0F 6F/7F/28/29) */
            if (pc[0] == 0x0F && (pc[1] == 0x28 || pc[1] == 0x29)) {
                if (mprotect((void *)page, mp_len, PROT_READ | PROT_WRITE | PROT_EXEC) != 0 && mp_len > 4096)
                    mprotect((void *)page, 4096, PROT_READ | PROT_WRITE | PROT_EXEC);
                pc[1] = (pc[1] == 0x28) ? 0x10 : 0x11; /* movups */
                patched = 1;
            } else if (pc[0] == 0x66 && pc[1] == 0x0F && (pc[2] == 0x6F || pc[2] == 0x7F)) {
                if (mprotect((void *)page, mp_len, PROT_READ | PROT_WRITE | PROT_EXEC) != 0 && mp_len > 4096)
                    mprotect((void *)page, 4096, PROT_READ | PROT_WRITE | PROT_EXEC);
                pc[0] = 0xF3; /* movdqu */
                patched = 1;
            } else if (pc[0] == 0x66 && pc[1] == 0x0F && (pc[2] == 0x28 || pc[2] == 0x29)) {
                if (mprotect((void *)page, mp_len, PROT_READ | PROT_WRITE | PROT_EXEC) != 0 && mp_len > 4096)
                    mprotect((void *)page, 4096, PROT_READ | PROT_WRITE | PROT_EXEC);
                pc[2] = (pc[2] == 0x28) ? 0x10 : 0x11; /* movupd */
                patched = 1;
            } else if (pc[0] == 0x0F && pc[1] == 0x2B) {
                if (mprotect((void *)page, mp_len, PROT_READ | PROT_WRITE | PROT_EXEC) != 0 && mp_len > 4096)
                    mprotect((void *)page, 4096, PROT_READ | PROT_WRITE | PROT_EXEC);
                pc[1] = 0x11; /* movntps -> movups */
                patched = 1;
            } else if (pc[0] == 0x66 && pc[1] == 0x0F && pc[2] == 0xE7) {
                if (mprotect((void *)page, mp_len, PROT_READ | PROT_WRITE | PROT_EXEC) != 0 && mp_len > 4096)
                    mprotect((void *)page, 4096, PROT_READ | PROT_WRITE | PROT_EXEC);
                pc[0] = 0xF3; pc[2] = 0x7F; /* movntdq -> movdqu */
                patched = 1;
            }
            if (patched) return;
            __android_log_print(ANDROID_LOG_ERROR, "ICS_SSE",
                "UNHANDLED SI_KERNEL at pc=%p esp=%p bytes=%02x %02x %02x %02x %02x %02x",
                pc, (void*)(uintptr_t)uc->uc_mcontext.gregs[7],
                pc[0], pc[1], pc[2], pc[3], pc[4], pc[5]);
        }
    }
    if (g_prev_segv_sa.sa_flags & SA_SIGINFO) {
        if (g_prev_segv_sa.sa_sigaction) g_prev_segv_sa.sa_sigaction(sig, si, uctx);
    } else if (g_prev_segv_sa.sa_handler != SIG_DFL && g_prev_segv_sa.sa_handler != SIG_IGN) {
        g_prev_segv_sa.sa_handler(sig);
    } else {
        g_sse_guard_active = 0;
        struct sigaction dfl;
        memset(&dfl, 0, sizeof(dfl));
        dfl.sa_handler = SIG_DFL;
        if (g_real_sigaction) {
            g_real_sigaction(SIGSEGV, &dfl, NULL);
        } else {
            signal(SIGSEGV, SIG_DFL);
        }
        raise(SIGSEGV);
    }
}

typedef int (*real_pthread_create_fn)(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *);
static real_pthread_create_fn g_real_pthread_create = NULL;
static pthread_once_t g_x86_libc_once = PTHREAD_ONCE_INIT;
static void init_x86_libc_fns(void) {
    g_real_sigaction = (real_sigaction_fn)dlsym(RTLD_NEXT, "sigaction");
    void *h = dlopen("libc.so", RTLD_NOW);
    if (h) {
        if (!g_real_sigaction) g_real_sigaction = (real_sigaction_fn)dlsym(h, "sigaction");
        g_real_pthread_create = (real_pthread_create_fn)dlsym(h, "pthread_create");
    }
}

int sigaction(int signum, const struct sigaction *act, struct sigaction *oldact) {
    pthread_once(&g_x86_libc_once, init_x86_libc_fns);
    if (!g_real_sigaction) return -1;
    if (g_sse_guard_active && signum == SIGSEGV && act != NULL &&
        !((act->sa_flags & SA_SIGINFO) && act->sa_sigaction == ics_x86_sse_align_handler)) {
        if (oldact) *oldact = g_prev_segv_sa;
        g_prev_segv_sa = *act;
        struct sigaction keep;
        memset(&keep, 0, sizeof(keep));
        keep.sa_sigaction = ics_x86_sse_align_handler;
        keep.sa_flags = SA_SIGINFO | SA_RESTART;
        return g_real_sigaction(SIGSEGV, &keep, NULL);
    }
    return g_real_sigaction(signum, act, oldact);
}

struct ics_thr_arg {
    void *(*fn)(void *);
    void *arg;
};

__attribute__((force_align_arg_pointer))
static void *ics_x86_thread_trampoline(void *p) {
    struct ics_thr_arg a = *(struct ics_thr_arg *)p;
    free(p);
    return a.fn(a.arg);
}

int pthread_create(pthread_t *thread, const pthread_attr_t *attr,
                   void *(*start_routine)(void *), void *arg) {
    pthread_once(&g_x86_libc_once, init_x86_libc_fns);
    if (!g_real_pthread_create) return -1;
    struct ics_thr_arg *ta = (struct ics_thr_arg *)malloc(sizeof(*ta));
    if (!ta) return g_real_pthread_create(thread, attr, start_routine, arg);
    ta->fn = start_routine;
    ta->arg = arg;
    int r = g_real_pthread_create(thread, attr, ics_x86_thread_trampoline, ta);
    if (r != 0) free(ta);
    return r;
}

void Java_j_00024_media_IcsMediaConfig_nativeInitIcsX86(void *env, void *cls) {
    (void)env; (void)cls;
    g_sse_guard_active = 1;
    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_sigaction = ics_x86_sse_align_handler;
    sa.sa_flags = SA_SIGINFO | SA_RESTART;
    sigaction(SIGSEGV, &sa, &g_prev_segv_sa);
}
#else
void Java_j_00024_media_IcsMediaConfig_nativeInitIcsX86(void *env, void *cls) {
    (void)env; (void)cls;
}
#endif

#include <malloc.h>
int posix_memalign(void **memptr, size_t alignment, size_t size) {
    if (!memptr || alignment < sizeof(void *) || (alignment & (alignment - 1)) != 0) return EINVAL;
    void *p = memalign(alignment, size);
    if (!p) return ENOMEM;
    *memptr = p;
    return 0;
}

__attribute__((constructor))
static void kk_shim_init(void) {
    stdin  = (FILE *)(__sF + 0);
    stdout = (FILE *)(__sF + 84);
    stderr = (FILE *)(__sF + 168);
    /* Do NOT call dlopen/dlsym inside DT_INIT_ARRAY: Android 4.0 ICS linker
       uses a non-recursive dl_lock! */
}

/* =========================================================================
 * 3. C++ thread_local destructor support (__cxa_thread_atexit_impl)
 * ========================================================================= */
typedef struct tls_dtor_node {
    void (*func)(void *);
    void *arg;
    struct tls_dtor_node *next;
} tls_dtor_node_t;

static pthread_key_t g_tls_dtor_key;
static pthread_once_t g_tls_dtor_once = PTHREAD_ONCE_INIT;

static void run_tls_dtors(void *head) {
    tls_dtor_node_t *cur = (tls_dtor_node_t *)head;
    while (cur) {
        tls_dtor_node_t *next = cur->next;
        void (*fn)(void *) = cur->func;
        void *arg = cur->arg;
        free(cur);
        if (fn) fn(arg);
        cur = next;
    }
}

static void init_tls_dtor_key(void) {
    pthread_key_create(&g_tls_dtor_key, run_tls_dtors);
}

int __cxa_thread_atexit_impl(void (*func)(void *), void *arg, void *dso_handle) {
    (void)dso_handle;
    pthread_once(&g_tls_dtor_once, init_tls_dtor_key);
    tls_dtor_node_t *node = (tls_dtor_node_t *)malloc(sizeof(tls_dtor_node_t));
    if (!node) return -1;
    node->func = func;
    node->arg = arg;
    node->next = (tls_dtor_node_t *)pthread_getspecific(g_tls_dtor_key);
    pthread_setspecific(g_tls_dtor_key, node);
    return 0;
}

int __register_atfork(void (*prepare)(void), void (*parent)(void),
                      void (*child)(void), void *dso_handle) {
    (void)dso_handle;
    return pthread_atfork(prepare, parent, child);
}

/* =========================================================================
 * 4. Fortified libc _chk wrappers (API 21-26 -> KitKat libc)
 * ========================================================================= */
extern ssize_t pread64(int fd, void *buf, size_t count, int64_t offset);
extern ssize_t pwrite64(int fd, const void *buf, size_t count, int64_t offset);

size_t __fwrite_chk(const void *buf, size_t size, size_t count, FILE *fp, size_t buf_size) {
    (void)buf_size;
    return fwrite(buf, size, count, fp);
}

ssize_t __write_chk(int fd, const void *buf, size_t count, size_t buf_size) {
    (void)buf_size;
    return write(fd, buf, count);
}

ssize_t __read_chk(int fd, void *buf, size_t count, size_t buf_size) {
    (void)buf_size;
    return read(fd, buf, count);
}

ssize_t __pread_chk(int fd, void *buf, size_t count, off_t offset, size_t buf_size) {
    (void)buf_size;
    return pread(fd, buf, count, offset);
}

ssize_t __pread64_chk(int fd, void *buf, size_t count, int64_t offset, size_t buf_size) {
    (void)buf_size;
    return pread64(fd, buf, count, offset);
}

ssize_t __pwrite64_chk(int fd, const void *buf, size_t count, int64_t offset, size_t buf_size) {
    (void)buf_size;
    return pwrite64(fd, buf, count, offset);
}

ssize_t __readlink_chk(const char *path, char *buf, size_t len, size_t buf_size) {
    (void)buf_size;
    return readlink(path, buf, len);
}

ssize_t __sendto_chk(int fd, const void *buf, size_t len, size_t buflen,
                     int flags, const struct sockaddr *dest, socklen_t addrlen) {
    (void)buflen;
    return sendto(fd, buf, len, flags, dest, addrlen);
}

void *__memchr_chk(const void *s, int c, size_t n, size_t actual_size) {
    (void)actual_size;
    return memchr(s, c, n);
}

char *__strncpy_chk2(char *dst, const char *src, size_t n, size_t dst_len, size_t src_len) {
    (void)dst_len;
    (void)src_len;
    return strncpy(dst, src, n);
}

void __FD_SET_chk(int fd, fd_set *set, size_t set_size) {
    (void)set_size;
    if (fd >= 0 && fd < FD_SETSIZE && set) {
        FD_SET(fd, set);
    }
}

void __FD_CLR_chk(int fd, fd_set *set, size_t set_size) {
    (void)set_size;
    if (fd >= 0 && fd < FD_SETSIZE && set) {
        FD_CLR(fd, set);
    }
}

int __FD_ISSET_chk(int fd, const fd_set *set, size_t set_size) {
    (void)set_size;
    if (fd >= 0 && fd < FD_SETSIZE && set) {
        return FD_ISSET(fd, set);
    }
    return 0;
}

/* =========================================================================
 * 5. Inline-turned-exported Bionic functions (API 21+)
 * ========================================================================= */
extern char *__progname;
extern long lrand48(void);
extern void srand48(long seedval);

sighandler_t signal(int signum, sighandler_t handler) {
    struct sigaction sa, osa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = handler;
    sa.sa_flags = SA_RESTART;
    if (sigaction(signum, &sa, &osa) < 0) return SIG_ERR;
    return osa.sa_handler;
}

int sigemptyset(sigset_t *set) {
    if (!set) { errno = EINVAL; return -1; }
    memset(set, 0, sizeof(*set));
    return 0;
}

int sigfillset(sigset_t *set) {
    if (!set) { errno = EINVAL; return -1; }
    memset(set, 0xff, sizeof(*set));
    return 0;
}

int sigaddset(sigset_t *set, int signum) {
    int bit = signum - 1;
    if (!set || bit < 0 || bit >= (int)(8 * sizeof(*set))) {
        errno = EINVAL;
        return -1;
    }
    unsigned long *p = (unsigned long *)set;
    const int bpw = (int)(8 * sizeof(unsigned long));
    p[bit / bpw] |= (1UL << (bit % bpw));
    return 0;
}

int sigismember(const sigset_t *set, int signum) {
    int bit = signum - 1;
    if (!set || bit < 0 || bit >= (int)(8 * sizeof(*set))) {
        errno = EINVAL;
        return -1;
    }
    const unsigned long *p = (const unsigned long *)set;
    const int bpw = (int)(8 * sizeof(unsigned long));
    return (p[bit / bpw] & (1UL << (bit % bpw))) != 0;
}

double atof(const char *nptr) {
    return strtod(nptr, NULL);
}

float strtof(const char *nptr, char **endptr) {
    return (float)strtod(nptr, endptr);
}

int rand(void) {
    return (int)lrand48();
}

void srand(unsigned int seed) {
    srand48((long)seed);
}

int getpagesize(void) {
    return 4096;
}

const char *getprogname(void) {
    return __progname ? __progname : "";
}

extern int kk_posix_strerror_r(int errnum, char *buf, size_t buflen) __asm__("strerror_r");
char *__gnu_strerror_r(int errnum, char *buf, size_t buflen) {
    if (buf && buflen > 0) {
        buf[0] = '\0';
        kk_posix_strerror_r(errnum, buf, buflen);
    }
    return buf;
}

struct cmsghdr *__cmsg_nxthdr(struct msghdr *mhdr, struct cmsghdr *cmsg) {
    if (!mhdr || !cmsg) return NULL;
    if (cmsg->cmsg_len < sizeof(struct cmsghdr)) return NULL;
    unsigned char *ptr = (unsigned char *)cmsg + CMSG_ALIGN(cmsg->cmsg_len);
    unsigned char *end = (unsigned char *)mhdr->msg_control + mhdr->msg_controllen;
    if (ptr + sizeof(struct cmsghdr) > end) return NULL;
    struct cmsghdr *next = (struct cmsghdr *)ptr;
    if (ptr + CMSG_ALIGN(next->cmsg_len) > end) return NULL;
    return next;
}

/* =========================================================================
 * 6. Syscall & System Property & Android runtime shims
 * ========================================================================= */
#ifndef __NR_epoll_create1
#if defined(__arm__)
#define __NR_epoll_create1 357
#elif defined(__i386__)
#define __NR_epoll_create1 329
#endif
#endif
extern int epoll_create(int size);

int epoll_create1(int flags) {
    int fd = (int)syscall(__NR_epoll_create1, flags);
    if (fd >= 0 || errno != ENOSYS) return fd;
    fd = epoll_create(1);
    if (fd >= 0 && (flags & 02000000 /* EPOLL_CLOEXEC / O_CLOEXEC */)) {
        fcntl(fd, F_SETFD, FD_CLOEXEC);
    }
    return fd;
}

int posix_fadvise(int fd, off_t offset, off_t len, int advice) {
    (void)fd; (void)offset; (void)len; (void)advice;
    return 0;
}

#include <sys/uio.h>
ssize_t process_vm_readv(pid_t pid, const struct iovec *local_iov, unsigned long liovcnt,
                         const struct iovec *remote_iov, unsigned long riovcnt, unsigned long flags) {
#ifdef __NR_process_vm_readv
    return (ssize_t)syscall(__NR_process_vm_readv, pid, local_iov, liovcnt, remote_iov, riovcnt, flags);
#else
    (void)pid; (void)local_iov; (void)liovcnt; (void)remote_iov; (void)riovcnt; (void)flags;
    errno = ENOSYS;
    return -1;
#endif
}

extern int futimens(int fd, const struct timespec times[2]);
int futimes(int fd, const struct timeval tv[2]) {
    if (!tv) return futimens(fd, NULL);
    struct timespec ts[2];
    ts[0].tv_sec  = tv[0].tv_sec;
    ts[0].tv_nsec = tv[0].tv_usec * 1000L;
    ts[1].tv_sec  = tv[1].tv_sec;
    ts[1].tv_nsec = tv[1].tv_usec * 1000L;
    return futimens(fd, ts);
}

int execvpe(const char *file, char *const argv[], char *const envp[]) {
    if (!file || !file[0]) { errno = ENOENT; return -1; }
    if (strchr(file, '/')) return execve(file, argv, envp);
    const char *path = getenv("PATH");
    if (!path) path = "/sbin:/vendor/bin:/system/sbin:/system/bin:/system/xbin";
    size_t flen = strlen(file);
    char buf[1024];
    const char *p = path;
    int saved_err = ENOENT;
    while (*p) {
        const char *colon = strchr(p, ':');
        size_t dlen = colon ? (size_t)(colon - p) : strlen(p);
        if (dlen + 1 + flen + 1 < sizeof(buf)) {
            if (dlen == 0) {
                memcpy(buf, file, flen + 1);
            } else {
                memcpy(buf, p, dlen);
                buf[dlen] = '/';
                memcpy(buf + dlen + 1, file, flen + 1);
            }
            execve(buf, argv, envp);
            if (errno != ENOENT && errno != ENOTDIR) saved_err = errno;
        }
        if (!colon) break;
        p = colon + 1;
    }
    errno = saved_err;
    return -1;
}

extern int __system_property_read(const void *pi, char *name, char *value);
void __system_property_read_callback(
    const void *pi,
    void (*callback)(void *cookie, const char *name, const char *value, uint32_t serial),
    void *cookie)
{
    char name[128] = {0};
    char value[128] = {0};
    if (pi) __system_property_read(pi, name, value);
    if (callback) callback(cookie, name, value, 0);
}

void *android_dlopen_ext(const char *filename, int flag, const void *extinfo) {
    (void)extinfo;
    return dlopen(filename, flag);
}

void android_set_abort_message(const char *msg) {
    __android_log_print(ANDROID_LOG_FATAL, "ChromeKK", "android_set_abort_message: %s",
                        msg ? msg : "(null)");
}

/* =========================================================================
 * 7. Locale & multibyte shims (API 21+)
 * ========================================================================= */
static int g_dummy_locale = 1;

locale_t newlocale(int category_mask, const char *locale, locale_t base) {
    (void)category_mask; (void)locale; (void)base;
    return (locale_t)&g_dummy_locale;
}

void freelocale(locale_t loc) {
    (void)loc;
}

locale_t uselocale(locale_t newloc) {
    (void)newloc;
    return (locale_t)&g_dummy_locale;
}

size_t __ctype_get_mb_cur_max(void) {
    return 4;
}

int iswlower_l(wint_t wc, locale_t loc) {
    (void)loc;
    return iswlower(wc);
}

size_t strftime_l(char *s, size_t max, const char *fmt, const struct tm *tm, locale_t loc) {
    (void)loc;
    return strftime(s, max, fmt, tm);
}

double strtod_l(const char *nptr, char **endptr, locale_t loc) {
    (void)loc;
    return strtod(nptr, endptr);
}

float strtof_l(const char *nptr, char **endptr, locale_t loc) {
    (void)loc;
    return (float)strtod(nptr, endptr);
}

long double strtold_l(const char *nptr, char **endptr, locale_t loc) {
    (void)loc;
    return (long double)strtod(nptr, endptr);
}

long long strtoll_l(const char *nptr, char **endptr, int base, locale_t loc) {
    (void)loc;
    return strtoll(nptr, endptr, base);
}

unsigned long long strtoull_l(const char *nptr, char **endptr, int base, locale_t loc) {
    (void)loc;
    return strtoull(nptr, endptr, base);
}

int mbtowc(wchar_t *pwc, const char *s, size_t n) {
    if (!s) return 0;
    mbstate_t st;
    memset(&st, 0, sizeof(st));
    size_t r = mbrtowc(pwc, s, n, &st);
    if (r == (size_t)-1 || r == (size_t)-2) return -1;
    return (int)r;
}

size_t mbsnrtowcs(wchar_t *dst, const char **src, size_t nms, size_t len, mbstate_t *ps) {
    mbstate_t local;
    if (!ps) { memset(&local, 0, sizeof(local)); ps = &local; }
    const char *s = *src;
    size_t count = 0;
    while (nms > 0 && (!dst || count < len)) {
        wchar_t wc = 0;
        size_t r = mbrtowc(&wc, s, nms, ps);
        if (r == (size_t)-1) {
            errno = EILSEQ;
            *src = s;
            return (size_t)-1;
        }
        if (r == (size_t)-2) {
            s += nms;
            break;
        }
        if (r == 0) {
            if (dst) dst[count] = L'\0';
            *src = NULL;
            return count;
        }
        if (dst) dst[count] = wc;
        s += r;
        nms -= r;
        count++;
    }
    *src = s;
    return count;
}

size_t wcsnrtombs(char *dst, const wchar_t **src, size_t nwc, size_t len, mbstate_t *ps) {
    mbstate_t local;
    if (!ps) { memset(&local, 0, sizeof(local)); ps = &local; }
    const wchar_t *ws = *src;
    size_t count = 0;
    char tmp[8];
    while (nwc > 0) {
        size_t r = wcrtomb(tmp, *ws, ps);
        if (r == (size_t)-1) {
            errno = EILSEQ;
            *src = ws;
            return (size_t)-1;
        }
        if (*ws == L'\0') {
            if (dst) {
                if (count >= len) break;
                dst[count] = '\0';
            }
            *src = NULL;
            return count;
        }
        if (dst) {
            if (count + r > len) break;
            memcpy(dst + count, tmp, r);
        }
        count += r;
        ws++;
        nwc--;
    }
    *src = ws;
    return count;
}

/* =========================================================================
 * 7b. API 24+ getifaddrs / freeifaddrs + API 29 fdsan / input weak shims
 *     (Chromium net::GetNetworkList calls getifaddrs() on ThreadPoolForeg
 *      without a NULL check because minSdk=26 -> SIGSEGV at pc=0 on KitKat!)
 * ========================================================================= */
void freeifaddrs(struct ifaddrs *ifa) {
    while (ifa) {
        struct ifaddrs *next = ifa->ifa_next;
        free(ifa->ifa_name);
        free(ifa->ifa_addr);
        free(ifa->ifa_netmask);
        free(ifa->ifa_broadaddr);
        free(ifa);
        ifa = next;
    }
}

int getifaddrs(struct ifaddrs **ifap) {
    if (!ifap) {
        errno = EINVAL;
        return -1;
    }
    *ifap = NULL;
    int fd = socket(AF_INET, SOCK_DGRAM, 0);
    if (fd < 0) {
        return -1;
    }
    size_t buf_sz = 64 * sizeof(struct ifreq);
    char *buf = (char *)malloc(buf_sz);
    if (!buf) {
        close(fd);
        errno = ENOMEM;
        return -1;
    }
    struct ifconf ifc;
    memset(&ifc, 0, sizeof(ifc));
    ifc.ifc_len = (int)buf_sz;
    ifc.ifc_buf = buf;
    if (ioctl(fd, SIOCGIFCONF, &ifc) < 0) {
        free(buf);
        close(fd);
        return -1;
    }
    struct ifaddrs *head = NULL;
    struct ifaddrs **tail = &head;
    char *ptr = buf;
    char *end = buf + ifc.ifc_len;
    while (ptr + sizeof(struct ifreq) <= end) {
        struct ifreq *ifr = (struct ifreq *)ptr;
        ptr += sizeof(struct ifreq);

        struct ifaddrs *node = (struct ifaddrs *)calloc(1, sizeof(struct ifaddrs));
        if (!node) continue;
        size_t nlen = strnlen(ifr->ifr_name, IFNAMSIZ);
        node->ifa_name = (char *)malloc(nlen + 1);
        if (node->ifa_name) {
            memcpy(node->ifa_name, ifr->ifr_name, nlen);
            node->ifa_name[nlen] = '\0';
        }
        if (ifr->ifr_addr.sa_family == AF_INET) {
            struct sockaddr_in *sa = (struct sockaddr_in *)malloc(sizeof(struct sockaddr_in));
            if (sa) {
                memcpy(sa, &ifr->ifr_addr, sizeof(struct sockaddr_in));
                node->ifa_addr = (struct sockaddr *)sa;
            }
        }
        struct ifreq tmp;
        memset(&tmp, 0, sizeof(tmp));
        memcpy(tmp.ifr_name, ifr->ifr_name, nlen);
        if (ioctl(fd, SIOCGIFFLAGS, &tmp) == 0) {
            node->ifa_flags = (unsigned int)tmp.ifr_flags;
        }
        memset(&tmp, 0, sizeof(tmp));
        memcpy(tmp.ifr_name, ifr->ifr_name, nlen);
        if (ioctl(fd, SIOCGIFNETMASK, &tmp) == 0 && tmp.ifr_netmask.sa_family == AF_INET) {
            struct sockaddr_in *nm = (struct sockaddr_in *)malloc(sizeof(struct sockaddr_in));
            if (nm) {
                memcpy(nm, &tmp.ifr_netmask, sizeof(struct sockaddr_in));
                node->ifa_netmask = (struct sockaddr *)nm;
            }
        }
        *tail = node;
        tail = &node->ifa_next;
    }
    free(buf);
    close(fd);
    *ifap = head;
    return 0;
}

void android_fdsan_exchange_owner_tag(int fd, uint64_t expected_tag, uint64_t new_tag) {
    (void)fd; (void)expected_tag; (void)new_tag;
}

int32_t AMotionEvent_getClassification(const void *motion_event) {
    (void)motion_event;
    return 0;
}

void AInputEvent_release(void *input_event) {
    (void)input_event;
}


/* =========================================================================
 * 7c. Android 4.0 ICS (API 14/15) missing Bionic / libm / libandroid symbols!
 * ========================================================================= */
#ifndef __NR_utimensat
#if defined(__arm__)
#define __NR_utimensat 348
#elif defined(__i386__)
#define __NR_utimensat 320
#endif
#endif

#ifndef __NR_timerfd_create
#if defined(__arm__)
#define __NR_timerfd_create 350
#define __NR_timerfd_settime 353
#elif defined(__i386__)
#define __NR_timerfd_create 322
#define __NR_timerfd_settime 325
#endif
#endif

#ifndef __NR_epoll_create1
#if defined(__arm__)
#define __NR_epoll_create1 357
#elif defined(__i386__)
#define __NR_epoll_create1 329
#endif
#endif

int futimens(int fd, const struct timespec times[2]) {
    return (int)syscall(__NR_utimensat, fd, NULL, times, 0);
}

int timerfd_create(int clockid, int flags) {
    return (int)syscall(__NR_timerfd_create, clockid, flags);
}

int timerfd_settime(int fd, int flags, const struct itimerspec *new_value, struct itimerspec *old_value) {
    return (int)syscall(__NR_timerfd_settime, fd, flags, new_value, old_value);
}

double log2(double x) {
    return log(x) * 1.44269504088896340736;
}

float log2f(float x) {
    return logf(x) * 1.44269504f;
}

float AMotionEvent_getHistoricalTouchMajor(const void *motion_event, size_t pointer_index, size_t history_index) {
    (void)motion_event; (void)pointer_index; (void)history_index;
    return 0.0f;
}

void *__memcpy_chk(void *dst, const void *src, size_t len, size_t dstlen) {
    (void)dstlen;
    return memcpy(dst, src, len);
}

void *__memset_chk(void *dst, int c, size_t len, size_t dstlen) {
    (void)dstlen;
    return memset(dst, c, len);
}

char *__strchr_chk(const char *s, int c, size_t slen) {
    (void)slen;
    return strchr(s, c);
}

size_t __strlcpy_chk(char *dst, const char *src, size_t size, size_t dstlen) {
    (void)dstlen;
    return strlcpy(dst, src, size);
}

size_t __strlen_chk(const char *s, size_t slen) {
    (void)slen;
    return strlen(s);
}

char *__strncat_chk(char *dst, const char *src, size_t n, size_t dstlen) {
    (void)dstlen;
    return strncat(dst, src, n);
}

int __vsnprintf_chk(char *dst, size_t size, int flags, size_t dstlen, const char *fmt, va_list ap) {
    (void)flags; (void)dstlen;
    return vsnprintf(dst, size, fmt, ap);
}

int __open_2(const char *path, int flags) {
    return open(path, flags);
}

int __openat_2(int dirfd, const char *path, int flags) {
    return openat(dirfd, path, flags);
}

unsigned long getauxval(unsigned long type) {
    int fd = open("/proc/self/auxv", O_RDONLY);
    if (fd < 0) return 0;
    unsigned long pair[2];
    unsigned long result = 0;
    while (read(fd, pair, sizeof(pair)) == (ssize_t)sizeof(pair)) {
        if (pair[0] == 0) break;
        if (pair[0] == type) {
            result = pair[1];
            break;
        }
    }
    close(fd);
    return result;
}

#ifdef __arm__
/* ARMv7 EABI memory helpers (missing in some Android 4.0 ICS ARMv7 libc.so builds!)
 * NOTE: ARM EABI __aeabi_memset takes (dest, n, c) — n and c are SWAPPED vs C memset(dest, c, n)! */
void __aeabi_memcpy(void *dest, const void *src, size_t n) { memcpy(dest, src, n); }
void __aeabi_memcpy4(void *dest, const void *src, size_t n) { memcpy(dest, src, n); }
void __aeabi_memcpy8(void *dest, const void *src, size_t n) { memcpy(dest, src, n); }
void __aeabi_memmove(void *dest, const void *src, size_t n) { memmove(dest, src, n); }
void __aeabi_memmove4(void *dest, const void *src, size_t n) { memmove(dest, src, n); }
void __aeabi_memmove8(void *dest, const void *src, size_t n) { memmove(dest, src, n); }
void __aeabi_memset(void *dest, size_t n, int c) { memset(dest, c, n); }
void __aeabi_memset4(void *dest, size_t n, int c) { memset(dest, c, n); }
void __aeabi_memset8(void *dest, size_t n, int c) { memset(dest, c, n); }
void __aeabi_memclr(void *dest, size_t n) { memset(dest, 0, n); }
void __aeabi_memclr4(void *dest, size_t n) { memset(dest, 0, n); }
void __aeabi_memclr8(void *dest, size_t n) { memset(dest, 0, n); }
#endif

/* =========================================================================
 * 8. libandroid API 26 stubs (ASensorManager_getInstanceForPackage, ANativeWindow_toSurface, AHardwareBuffer)
 * ========================================================================= */
extern void *ASensorManager_getInstance(void);
void *ASensorManager_getInstanceForPackage(const char *packageName) {
    (void)packageName;
    return ASensorManager_getInstance();
}

void *ANativeWindow_toSurface(void *env, void *window) {
    (void)env; (void)window;
    return NULL;
}

int AHardwareBuffer_allocate(const void *desc, void **outBuffer) {
    (void)desc;
    if (outBuffer) *outBuffer = NULL;
    return -38; /* -ENOSYS */
}

#include <sys/mman.h>
static volatile int g_codec_toggle_done = 0;

/* Called by IcsMediaConfig.onNativeLibraryLoaded() right AFTER libmonochrome.so is mapped!
 * When the user enables "VP9 / AV1 Video Codecs" in Settings, restores video/webm, vp09, av01 in .rodata. */
void Java_j_00024_media_IcsMediaConfig_nativeApplyCodecToggle(void *env, void *cls) {
    (void)env; (void)cls;
    if (g_codec_toggle_done) return;
    g_codec_toggle_done = 1;
    /* Caller IcsMediaConfig.onNativeLibraryLoaded() already checks getFilesDir()/ics_vp9_av1_on
     * (works across primary, secondary users /data/user/<id>/..., and work profiles). */
    FILE *fp = fopen("/proc/self/maps", "r");
    if (!fp) return;
    char line[512];
    int patched = 0;
    while (fgets(line, sizeof(line), fp) && patched < 3) {
        if (!strstr(line, "libmonochrome.so")) continue;
        unsigned long start = 0, end = 0;
        char perms[8];
        if (sscanf(line, "%lx-%lx %7s", &start, &end, perms) != 3) continue;
        if (perms[0] != 'r') continue;
        size_t map_len = (end > start) ? (size_t)(end - start) : 0;
        if (map_len == 0 || map_len > 160UL * 1024UL * 1024UL) continue;
        /* .rodata lives within the first 16 MB of libmonochrome.so's first PT_LOAD (avoid scanning 70MB of .text!) */
        size_t len = map_len > (16UL * 1024UL * 1024UL) ? (16UL * 1024UL * 1024UL) : map_len;
        unsigned char *p = (unsigned char *)start;
        int orig_prot = PROT_READ | (perms[1] == 'w' ? PROT_WRITE : 0) | (perms[2] == 'x' ? PROT_EXEC : 0);
        for (size_t i = 0; i + 6 <= len; i++) {
            if (p[i] == 0 && p[i + 5] == 0) {
                if (p[i + 1] == 'v' && p[i + 2] == 'p' && p[i + 3] == '0' && p[i + 4] == '_') {
                    uintptr_t page = ((uintptr_t)(p + i + 4)) & ~(uintptr_t)4095;
                    if ((orig_prot & PROT_WRITE) || mprotect((void *)page, 4096, orig_prot | PROT_WRITE) == 0) {
                        p[i + 4] = '9';
                        if (!(orig_prot & PROT_WRITE)) mprotect((void *)page, 4096, orig_prot);
                        patched++;
                    }
                } else if (p[i + 1] == 'a' && p[i + 2] == 'v' && p[i + 3] == '0' && p[i + 4] == '_') {
                    uintptr_t page = ((uintptr_t)(p + i + 4)) & ~(uintptr_t)4095;
                    if ((orig_prot & PROT_WRITE) || mprotect((void *)page, 4096, orig_prot | PROT_WRITE) == 0) {
                        p[i + 4] = '1';
                        if (!(orig_prot & PROT_WRITE)) mprotect((void *)page, 4096, orig_prot);
                        patched++;
                    }
                }
            }
            if (i + 12 <= len && p[i] == 0 && p[i + 11] == 0 && memcmp(p + i + 1, "video/web_", 10) == 0) {
                uintptr_t page = ((uintptr_t)(p + i + 10)) & ~(uintptr_t)4095;
                if ((orig_prot & PROT_WRITE) || mprotect((void *)page, 4096, orig_prot | PROT_WRITE) == 0) {
                    p[i + 10] = 'm';
                    if (!(orig_prot & PROT_WRITE)) mprotect((void *)page, 4096, orig_prot);
                    patched++;
                }
            }
        }
    }
    fclose(fp);
    if (patched > 0) {
        __android_log_print(ANDROID_LOG_INFO, "IcsMediaConfig", "VP9/AV1 enabled in memory (%d strings restored)", patched);
    }
}

/* =========================================================================
 * 9. AAudio API 26 stubs (AAUDIO_ERROR_UNIMPLEMENTED = -897)
 * ========================================================================= */
int AAudio_createStreamBuilder(void **b) { if (b) *b = NULL; return -897; }
int AAudioStreamBuilder_delete(void *b) { (void)b; return 0; }
int AAudioStreamBuilder_openStream(void *b, void **s) { (void)b; if (s) *s = NULL; return -897; }
void AAudioStreamBuilder_setChannelCount(void *b, int32_t c) { (void)b; (void)c; }
void AAudioStreamBuilder_setDataCallback(void *b, void *cb, void *ud) { (void)b; (void)cb; (void)ud; }
void AAudioStreamBuilder_setDeviceId(void *b, int32_t id) { (void)b; (void)id; }
void AAudioStreamBuilder_setDirection(void *b, int32_t d) { (void)b; (void)d; }
void AAudioStreamBuilder_setErrorCallback(void *b, void *cb, void *ud) { (void)b; (void)cb; (void)ud; }
void AAudioStreamBuilder_setFormat(void *b, int32_t f) { (void)b; (void)f; }
void AAudioStreamBuilder_setFramesPerDataCallback(void *b, int32_t f) { (void)b; (void)f; }
void AAudioStreamBuilder_setPerformanceMode(void *b, int32_t m) { (void)b; (void)m; }
void AAudioStreamBuilder_setSampleRate(void *b, int32_t r) { (void)b; (void)r; }
int AAudioStream_close(void *s) { (void)s; return 0; }
int32_t AAudioStream_getDeviceId(void *s) { (void)s; return 0; }
int32_t AAudioStream_getFormat(void *s) { (void)s; return 0; }
int32_t AAudioStream_getFramesPerBurst(void *s) { (void)s; return 0; }
int64_t AAudioStream_getFramesRead(void *s) { (void)s; return 0; }
int64_t AAudioStream_getFramesWritten(void *s) { (void)s; return 0; }
int AAudioStream_getTimestamp(void *s, clockid_t clk, int64_t *pos, int64_t *ns) {
    (void)s; (void)clk; if (pos) *pos = 0; if (ns) *ns = 0; return -897;
}
int AAudioStream_requestStart(void *s) { (void)s; return -897; }
int AAudioStream_requestStop(void *s) { (void)s; return -897; }
int32_t AAudioStream_setBufferSizeInFrames(void *s, int32_t f) { (void)s; (void)f; return -897; }
int AAudioStream_waitForStateChange(void *s, int32_t in_st, int32_t *next_st, int64_t timeout) {
    (void)s; (void)in_st; if (next_st) *next_st = 0; (void)timeout; return -897;
}
'''

LIBMEDIANDK_C = r'''
#include <stddef.h>
#include <stdint.h>

/* AMEDIA_ERROR_UNSUPPORTED = -10000 */
#define AMEDIA_ERR (-10000)

/* AMEDIAFORMAT_KEY_* string pointer objects (const char*) */
const char *AMEDIAFORMAT_KEY_BIT_RATE         = "bitrate";
const char *AMEDIAFORMAT_KEY_CHANNEL_COUNT    = "channel-count";
const char *AMEDIAFORMAT_KEY_COLOR_FORMAT     = "color-format";
const char *AMEDIAFORMAT_KEY_FRAME_RATE       = "frame-rate";
const char *AMEDIAFORMAT_KEY_HEIGHT           = "height";
const char *AMEDIAFORMAT_KEY_IS_ADTS          = "is-adts";
const char *AMEDIAFORMAT_KEY_I_FRAME_INTERVAL = "i-frame-interval";
const char *AMEDIAFORMAT_KEY_MAX_INPUT_SIZE   = "max-input-size";
const char *AMEDIAFORMAT_KEY_MIME             = "mime";
const char *AMEDIAFORMAT_KEY_SAMPLE_RATE      = "sample-rate";
const char *AMEDIAFORMAT_KEY_STRIDE           = "stride";
const char *AMEDIAFORMAT_KEY_WIDTH            = "width";

/* AMediaCodec stubs */
void *AMediaCodec_createCodecByName(const char *name) { (void)name; return NULL; }
void *AMediaCodec_createEncoderByType(const char *mime) { (void)mime; return NULL; }
int AMediaCodec_delete(void *codec) { (void)codec; return 0; }
int AMediaCodec_configure(void *codec, const void *format, void *surface, void *crypto, uint32_t flags) {
    (void)codec; (void)format; (void)surface; (void)crypto; (void)flags; return AMEDIA_ERR;
}
int AMediaCodec_start(void *codec) { (void)codec; return AMEDIA_ERR; }
int AMediaCodec_stop(void *codec) { (void)codec; return 0; }
uint8_t *AMediaCodec_getInputBuffer(void *codec, size_t idx, size_t *out_size) {
    (void)codec; (void)idx; if (out_size) *out_size = 0; return NULL;
}
uint8_t *AMediaCodec_getOutputBuffer(void *codec, size_t idx, size_t *out_size) {
    (void)codec; (void)idx; if (out_size) *out_size = 0; return NULL;
}
int AMediaCodec_queueInputBuffer(void *codec, size_t idx, size_t off, size_t sz, uint64_t time, uint32_t flags) {
    (void)codec; (void)idx; (void)off; (void)sz; (void)time; (void)flags; return AMEDIA_ERR;
}
int AMediaCodec_releaseOutputBuffer(void *codec, size_t idx, int render) {
    (void)codec; (void)idx; (void)render; return AMEDIA_ERR;
}
int AMediaCodec_setParameters(void *codec, const void *params) {
    (void)codec; (void)params; return AMEDIA_ERR;
}

/* AMediaFormat stubs */
void *AMediaFormat_new(void) { return NULL; }
int AMediaFormat_delete(void *fmt) { (void)fmt; return 0; }
int AMediaFormat_getInt32(void *fmt, const char *name, int32_t *out) {
    (void)fmt; (void)name; if (out) *out = 0; return 0;
}
void AMediaFormat_setInt32(void *fmt, const char *name, int32_t val) {
    (void)fmt; (void)name; (void)val;
}
void AMediaFormat_setString(void *fmt, const char *name, const char *val) {
    (void)fmt; (void)name; (void)val;
}

/* AImageReader / AImage stubs (API 24-26, live in libmediandk.so) */
int AImageReader_newWithUsage(int32_t w, int32_t h, int32_t fmt, uint64_t usage, int32_t maxImgs, void **reader) {
    (void)w; (void)h; (void)fmt; (void)usage; (void)maxImgs; if (reader) *reader = NULL; return AMEDIA_ERR;
}
void AImageReader_delete(void *reader) { (void)reader; }
int AImageReader_getWindow(void *reader, void **window) { (void)reader; if (window) *window = NULL; return AMEDIA_ERR; }
int AImageReader_setImageListener(void *reader, void *listener) { (void)reader; (void)listener; return AMEDIA_ERR; }
int AImageReader_acquireLatestImageAsync(void *reader, void **img, int *fence) {
    (void)reader; if (img) *img = NULL; if (fence) *fence = -1; return AMEDIA_ERR;
}
int AImageReader_acquireNextImageAsync(void *reader, void **img, int *fence) {
    (void)reader; if (img) *img = NULL; if (fence) *fence = -1; return AMEDIA_ERR;
}
void AImage_delete(void *img) { (void)img; }
void AImage_deleteAsync(void *img, int fence) { (void)img; (void)fence; }
int AImage_getCropRect(const void *img, void *rect) { (void)img; (void)rect; return AMEDIA_ERR; }
int AImage_getHardwareBuffer(const void *img, void **buf) { (void)img; if (buf) *buf = NULL; return AMEDIA_ERR; }
int AImage_getWidth(const void *img, int32_t *w) { (void)img; if (w) *w = 0; return AMEDIA_ERR; }
int AImage_getHeight(const void *img, int32_t *h) { (void)img; if (h) *h = 0; return AMEDIA_ERR; }
'''

LIBOPENKKES_C = r'''
/*
 * libOpenKKES.so — Transparent OpenSL ES Float32 -> PCM16 adapter for Android 4.4 KitKat (API 19).
 * Chrome 138's OpenSLESOutputStream requests SL_ANDROID_DATAFORMAT_PCM_EX (formatType=4, float32),
 * which Android 4.4's /system/lib/libOpenSLES.so rejects with SL_RESULT_PARAMETER_INVALID.
 * This shim converts PCM_EX float32 streams to KitKat-native SL_DATAFORMAT_PCM (16-bit signed PCM)
 * and translates float32 buffers -> int16 on-the-fly inside Enqueue(), on both x86 and ARMv7.
 */
#define SL_IID_ENGINE _hdr_SL_IID_ENGINE
#define SL_IID_PLAY _hdr_SL_IID_PLAY
#define SL_IID_VOLUME _hdr_SL_IID_VOLUME
#define SL_IID_RECORD _hdr_SL_IID_RECORD
#define SL_IID_BUFFERQUEUE _hdr_SL_IID_BUFFERQUEUE
#define SL_IID_ANDROIDSIMPLEBUFFERQUEUE _hdr_SL_IID_ANDROIDSIMPLEBUFFERQUEUE
#define SL_IID_ANDROIDCONFIGURATION _hdr_SL_IID_ANDROIDCONFIGURATION
#include <SLES/OpenSLES.h>
#include <SLES/OpenSLES_Android.h>
#undef SL_IID_ENGINE
#undef SL_IID_PLAY
#undef SL_IID_VOLUME
#undef SL_IID_RECORD
#undef SL_IID_BUFFERQUEUE
#undef SL_IID_ANDROIDSIMPLEBUFFERQUEUE
#undef SL_IID_ANDROIDCONFIGURATION

#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <android/log.h>

/* Exact Khronos OpenSL ES 1.0.1 & Android NDK UUIDs (verified from ICS /system/lib/libwilhelm.so).
 * Initializing in .data eliminates BOTH pure-BSS PT_LOAD AND dlopen() inside DT_INIT_ARRAY! */
static const struct SLInterfaceID_ kSL_IID_ENGINE = { 0x8d97c260u, 0xddd4u, 0x11dbu, 0x958fu, { 0x00, 0x02, 0xa5, 0xd5, 0xc5, 0x1b } };
static const struct SLInterfaceID_ kSL_IID_PLAY = { 0xef0bd9c0u, 0xddd7u, 0x11dbu, 0xbf49u, { 0x00, 0x02, 0xa5, 0xd5, 0xc5, 0x1b } };
static const struct SLInterfaceID_ kSL_IID_VOLUME = { 0x09e8ede0u, 0xdddeu, 0x11dbu, 0xb4f6u, { 0x00, 0x02, 0xa5, 0xd5, 0xc5, 0x1b } };
static const struct SLInterfaceID_ kSL_IID_RECORD = { 0xc5657aa0u, 0xdddbu, 0x11dbu, 0x82f7u, { 0x00, 0x02, 0xa5, 0xd5, 0xc5, 0x1b } };
static const struct SLInterfaceID_ kSL_IID_BUFFERQUEUE = { 0x2bc99cc0u, 0xddd4u, 0x11dbu, 0x8d99u, { 0x00, 0x02, 0xa5, 0xd5, 0xc5, 0x1b } };
static const struct SLInterfaceID_ kSL_IID_ANDROIDSIMPLEBUFFERQUEUE = { 0x198e4940u, 0xc5d7u, 0x11dfu, 0xa2a6u, { 0x00, 0x02, 0xa5, 0xd5, 0xc5, 0x1b } };
static const struct SLInterfaceID_ kSL_IID_ANDROIDCONFIGURATION = { 0x89f6a7e0u, 0xbeacu, 0x11dfu, 0x8b5cu, { 0x00, 0x02, 0xa5, 0xd5, 0xc5, 0x1b } };

SLInterfaceID SL_IID_ENGINE = &kSL_IID_ENGINE;
SLInterfaceID SL_IID_PLAY = &kSL_IID_PLAY;
SLInterfaceID SL_IID_VOLUME = &kSL_IID_VOLUME;
SLInterfaceID SL_IID_RECORD = &kSL_IID_RECORD;
SLInterfaceID SL_IID_BUFFERQUEUE = &kSL_IID_BUFFERQUEUE;
SLInterfaceID SL_IID_ANDROIDSIMPLEBUFFERQUEUE = &kSL_IID_ANDROIDSIMPLEBUFFERQUEUE;
SLInterfaceID SL_IID_ANDROIDCONFIGURATION = &kSL_IID_ANDROIDCONFIGURATION;

typedef SLresult (*fn_slCreateEngine)(
    SLObjectItf *, SLuint32, const SLEngineOption *, SLuint32,
    const SLInterfaceID *, const SLboolean *);

static pthread_mutex_t g_sles_lock = PTHREAD_MUTEX_INITIALIZER;
static void *g_sles_handle = (void *)1; /* sentinel in .data, not .bss */
static fn_slCreateEngine g_real_slCreateEngine = NULL;

static void copy_iid(const char *name, SLInterfaceID *dst) {
    SLInterfaceID *sym = (SLInterfaceID *)dlsym(g_sles_handle, name);
    if (sym && *sym) *dst = *sym;
}

/* Lazy init on first slCreateEngine() — NEVER call dlopen() inside DT_INIT_ARRAY on Android 4.0 ICS! */
static void ensure_sles(void) {
    if (g_real_slCreateEngine != NULL) return;
    pthread_mutex_lock(&g_sles_lock);
    if (g_real_slCreateEngine == NULL) {
        /* Use soname first so Android 7.0+ (API 24+) linker namespaces allow loading public NDK libOpenSLES.so! */
        void *h = dlopen("libOpenSLES.so", RTLD_NOW);
        if (!h) h = dlopen("/system/lib/libOpenSLES.so", RTLD_NOW);
        if (h) {
            g_sles_handle = h;
            copy_iid("SL_IID_ENGINE", &SL_IID_ENGINE);
            copy_iid("SL_IID_PLAY", &SL_IID_PLAY);
            copy_iid("SL_IID_VOLUME", &SL_IID_VOLUME);
            copy_iid("SL_IID_RECORD", &SL_IID_RECORD);
            copy_iid("SL_IID_BUFFERQUEUE", &SL_IID_BUFFERQUEUE);
            copy_iid("SL_IID_ANDROIDSIMPLEBUFFERQUEUE", &SL_IID_ANDROIDSIMPLEBUFFERQUEUE);
            copy_iid("SL_IID_ANDROIDCONFIGURATION", &SL_IID_ANDROIDCONFIGURATION);
            g_real_slCreateEngine = (fn_slCreateEngine)dlsym(h, "slCreateEngine");
        }
    }
    pthread_mutex_unlock(&g_sles_lock);
}

static int iid_eq(const SLInterfaceID a, const SLInterfaceID b) {
    if (a == b) return 1;
    if (!a || !b) return 0;
    return memcmp(a, b, sizeof(struct SLInterfaceID_)) == 0;
}

/* Map our static kSL_IID_* pointers (which Chrome may have cached before ensure_sles())
 * to the real pointers exported by /system/lib/libOpenSLES.so! */
static SLInterfaceID translate_iid(const SLInterfaceID iid) {
    if (!iid) return iid;
    if (iid_eq(iid, &kSL_IID_ENGINE)) return SL_IID_ENGINE;
    if (iid_eq(iid, &kSL_IID_PLAY)) return SL_IID_PLAY;
    if (iid_eq(iid, &kSL_IID_VOLUME)) return SL_IID_VOLUME;
    if (iid_eq(iid, &kSL_IID_RECORD)) return SL_IID_RECORD;
    if (iid_eq(iid, &kSL_IID_BUFFERQUEUE)) return SL_IID_BUFFERQUEUE;
    if (iid_eq(iid, &kSL_IID_ANDROIDSIMPLEBUFFERQUEUE)) return SL_IID_ANDROIDSIMPLEBUFFERQUEUE;
    if (iid_eq(iid, &kSL_IID_ANDROIDCONFIGURATION)) return SL_IID_ANDROIDCONFIGURATION;
    return iid;
}

/* ---------- AndroidConfiguration Proxy (ignore API 25+ keys like androidPerformanceMode) ---------- */
typedef struct {
    const struct SLAndroidConfigurationItf_ *vtable;
    SLAndroidConfigurationItf real_cfg;
} ConfigProxy;

static SLresult cfg_SetConfiguration(SLAndroidConfigurationItf self,
                                     const SLchar *configKey,
                                     const void *pConfigValue,
                                     SLuint32 valueSize) {
    ConfigProxy *c = (ConfigProxy *)self;
    if (!c || !c->real_cfg) return SL_RESULT_SUCCESS;
    SLresult r = (*c->real_cfg)->SetConfiguration(c->real_cfg, configKey, pConfigValue, valueSize);
    if (r == SL_RESULT_PARAMETER_INVALID || r == SL_RESULT_FEATURE_UNSUPPORTED) {
        __android_log_print(ANDROID_LOG_INFO, "OpenKKES",
            "Ignored unsupported API 25+ SetConfiguration key=%s (r=%u) -> SL_RESULT_SUCCESS",
            configKey ? (const char *)configKey : "(null)", (unsigned)r);
        return SL_RESULT_SUCCESS;
    }
    return r;
}

static SLresult cfg_GetConfiguration(SLAndroidConfigurationItf self,
                                     const SLchar *configKey,
                                     SLuint32 *pValueSize,
                                     void *pConfigValue) {
    ConfigProxy *c = (ConfigProxy *)self;
    if (!c || !c->real_cfg) return SL_RESULT_PARAMETER_INVALID;
    return (*c->real_cfg)->GetConfiguration(c->real_cfg, configKey, pValueSize, pConfigValue);
}

static SLresult cfg_AcquireJavaProxy(SLAndroidConfigurationItf self, SLuint32 proxyType, jobject *pProxyObj) {
    (void)self; (void)proxyType; (void)pProxyObj;
    return SL_RESULT_FEATURE_UNSUPPORTED;
}

static SLresult cfg_ReleaseJavaProxy(SLAndroidConfigurationItf self, SLuint32 proxyType) {
    (void)self; (void)proxyType;
    return SL_RESULT_FEATURE_UNSUPPORTED;
}

static const struct SLAndroidConfigurationItf_ kConfigVtable = {
    cfg_SetConfiguration, cfg_GetConfiguration, cfg_AcquireJavaProxy, cfg_ReleaseJavaProxy
};

/* ---------- BufferQueue Float32 -> Int16 Proxy ---------- */
#define KK_RING_SLOTS 8
typedef struct {
    const struct SLAndroidSimpleBufferQueueItf_ *vtable;
    SLAndroidSimpleBufferQueueItf real_bq;
    slAndroidSimpleBufferQueueCallback user_cb;
    void *user_ctx;
    int16_t *ring[KK_RING_SLOTS];
    size_t ring_cap[KK_RING_SLOTS];
    uint32_t ring_idx;
} BQProxy;

static void bq_trampoline(SLAndroidSimpleBufferQueueItf caller, void *pContext) {
    (void)caller;
    BQProxy *p = (BQProxy *)pContext;
    if (p && p->user_cb) {
        p->user_cb((SLAndroidSimpleBufferQueueItf)&p->vtable, p->user_ctx);
    }
}

static SLresult bq_Enqueue(SLAndroidSimpleBufferQueueItf self, const void *pBuffer, SLuint32 size) {
    BQProxy *p = (BQProxy *)self;
    if (!p || !p->real_bq || !pBuffer || size < sizeof(float)) return SL_RESULT_PARAMETER_INVALID;
    size_t n_samples = size / sizeof(float);
    uint32_t idx = p->ring_idx++;
    uint32_t slot = idx & (KK_RING_SLOTS - 1);
    if (p->ring_cap[slot] < n_samples) {
        size_t new_cap = n_samples < 4096 ? 4096 : n_samples;
        int16_t *nb = (int16_t *)realloc(p->ring[slot], new_cap * sizeof(int16_t));
        if (!nb) return SL_RESULT_MEMORY_FAILURE;
        p->ring[slot] = nb;
        p->ring_cap[slot] = new_cap;
    }
    const float *src = (const float *)pBuffer;
    int16_t *dst = p->ring[slot];
    for (size_t i = 0; i < n_samples; i++) {
        float v = src[i];
        if (v >= 1.0f) dst[i] = 32767;
        else if (v <= -1.0f) dst[i] = -32768;
        else dst[i] = (int16_t)(v * 32767.0f);
    }
    return (*p->real_bq)->Enqueue(p->real_bq, dst, (SLuint32)(n_samples * sizeof(int16_t)));
}

static SLresult bq_Clear(SLAndroidSimpleBufferQueueItf self) {
    BQProxy *p = (BQProxy *)self;
    return (*p->real_bq)->Clear(p->real_bq);
}

static SLresult bq_GetState(SLAndroidSimpleBufferQueueItf self, SLAndroidSimpleBufferQueueState *pState) {
    BQProxy *p = (BQProxy *)self;
    return (*p->real_bq)->GetState(p->real_bq, pState);
}

static SLresult bq_RegisterCallback(SLAndroidSimpleBufferQueueItf self,
                                    slAndroidSimpleBufferQueueCallback cb, void *ctx) {
    BQProxy *p = (BQProxy *)self;
    p->user_cb = cb;
    p->user_ctx = ctx;
    if (!cb) return (*p->real_bq)->RegisterCallback(p->real_bq, NULL, NULL);
    return (*p->real_bq)->RegisterCallback(p->real_bq, bq_trampoline, p);
}

static const struct SLAndroidSimpleBufferQueueItf_ kBQVtable = {
    bq_Enqueue, bq_Clear, bq_GetState, bq_RegisterCallback
};

/* ---------- Player SLObjectItf Proxy ---------- */
typedef struct {
    const struct SLObjectItf_ *vtable;
    SLObjectItf real_obj;
    int is_float;
    BQProxy bq;
    int bq_init;
    ConfigProxy cfg;
    int cfg_init;
} PlayerObjProxy;

static SLresult pobj_Realize(SLObjectItf s, SLboolean a) { return (*((PlayerObjProxy *)s)->real_obj)->Realize(((PlayerObjProxy *)s)->real_obj, a); }
static SLresult pobj_Resume(SLObjectItf s, SLboolean a) { return (*((PlayerObjProxy *)s)->real_obj)->Resume(((PlayerObjProxy *)s)->real_obj, a); }
static SLresult pobj_GetState(SLObjectItf s, SLuint32 *st) { return (*((PlayerObjProxy *)s)->real_obj)->GetState(((PlayerObjProxy *)s)->real_obj, st); }
static SLresult pobj_RegisterCallback(SLObjectItf s, slObjectCallback cb, void *ctx) { return (*((PlayerObjProxy *)s)->real_obj)->RegisterCallback(((PlayerObjProxy *)s)->real_obj, cb, ctx); }
static void pobj_AbortAsync(SLObjectItf s) { (*((PlayerObjProxy *)s)->real_obj)->AbortAsyncOperation(((PlayerObjProxy *)s)->real_obj); }
static SLresult pobj_SetPrio(SLObjectItf s, SLint32 p, SLboolean pr) { return (*((PlayerObjProxy *)s)->real_obj)->SetPriority(((PlayerObjProxy *)s)->real_obj, p, pr); }
static SLresult pobj_GetPrio(SLObjectItf s, SLint32 *p, SLboolean *pr) { return (*((PlayerObjProxy *)s)->real_obj)->GetPriority(((PlayerObjProxy *)s)->real_obj, p, pr); }
static SLresult pobj_SetLoss(SLObjectItf s, SLint16 n, SLInterfaceID *i, SLboolean e) { return (*((PlayerObjProxy *)s)->real_obj)->SetLossOfControlInterfaces(((PlayerObjProxy *)s)->real_obj, n, i, e); }

static SLresult pobj_GetInterface(SLObjectItf s, const SLInterfaceID iid, void *pItf) {
    PlayerObjProxy *p = (PlayerObjProxy *)s;
    void *real_itf = NULL;
    SLInterfaceID real_iid = translate_iid(iid);
    SLresult r = (*p->real_obj)->GetInterface(p->real_obj, real_iid, &real_itf);
    if (r != SL_RESULT_SUCCESS) return r;
    if (iid_eq(real_iid, SL_IID_ANDROIDCONFIGURATION)) {
        if (!p->cfg_init) {
            p->cfg.vtable = &kConfigVtable;
            p->cfg.real_cfg = (SLAndroidConfigurationItf)real_itf;
            p->cfg_init = 1;
        }
        *(SLAndroidConfigurationItf *)pItf = (SLAndroidConfigurationItf)&p->cfg.vtable;
        return SL_RESULT_SUCCESS;
    }
    if (p->is_float && (iid_eq(real_iid, SL_IID_ANDROIDSIMPLEBUFFERQUEUE) || iid_eq(real_iid, SL_IID_BUFFERQUEUE))) {
        if (!p->bq_init) {
            memset(&p->bq, 0, sizeof(p->bq));
            p->bq.vtable = &kBQVtable;
            p->bq.real_bq = (SLAndroidSimpleBufferQueueItf)real_itf;
            p->bq_init = 1;
        }
        *(SLAndroidSimpleBufferQueueItf *)pItf = (SLAndroidSimpleBufferQueueItf)&p->bq.vtable;
        return SL_RESULT_SUCCESS;
    }
    *(void **)pItf = real_itf;
    return SL_RESULT_SUCCESS;
}

static void pobj_Destroy(SLObjectItf s) {
    PlayerObjProxy *p = (PlayerObjProxy *)s;
    if (!p) return;
    if (p->real_obj) (*p->real_obj)->Destroy(p->real_obj);
    if (p->bq_init) {
        for (int i = 0; i < KK_RING_SLOTS; i++) free(p->bq.ring[i]);
    }
    free(p);
}

static const struct SLObjectItf_ kPlayerObjVtable = {
    pobj_Realize, pobj_Resume, pobj_GetState, pobj_GetInterface,
    pobj_RegisterCallback, pobj_AbortAsync, pobj_Destroy,
    pobj_SetPrio, pobj_GetPrio, pobj_SetLoss
};

/* ---------- Engine SLEngineItf Proxy ---------- */
typedef struct {
    const struct SLEngineItf_ *vtable;
    SLEngineItf real_eng;
} EngineItfProxy;

static SLresult eng_CreateLED(SLEngineItf s, SLObjectItf *d, SLuint32 id, SLuint32 n, const SLInterfaceID *i, const SLboolean *r) { return (*((EngineItfProxy *)s)->real_eng)->CreateLEDDevice(((EngineItfProxy *)s)->real_eng, d, id, n, i, r); }
static SLresult eng_CreateVibra(SLEngineItf s, SLObjectItf *d, SLuint32 id, SLuint32 n, const SLInterfaceID *i, const SLboolean *r) { return (*((EngineItfProxy *)s)->real_eng)->CreateVibraDevice(((EngineItfProxy *)s)->real_eng, d, id, n, i, r); }
static SLresult eng_CreateRecorder(SLEngineItf s, SLObjectItf *d, SLDataSource *src, SLDataSink *snk, SLuint32 n, const SLInterfaceID *i, const SLboolean *r) {
    SLInterfaceID realIds[16];
    const SLInterfaceID *useIds = i;
    if (i && n > 0 && n <= 16) {
        for (SLuint32 k = 0; k < n; k++) realIds[k] = translate_iid(i[k]);
        useIds = realIds;
    }
    return (*((EngineItfProxy *)s)->real_eng)->CreateAudioRecorder(((EngineItfProxy *)s)->real_eng, d, src, snk, n, useIds, r);
}
static SLresult eng_CreateMidi(SLEngineItf s, SLObjectItf *d, SLDataSource *a, SLDataSource *b, SLDataSink *c, SLDataSink *v, SLDataSink *l, SLuint32 n, const SLInterfaceID *i, const SLboolean *r) { return (*((EngineItfProxy *)s)->real_eng)->CreateMidiPlayer(((EngineItfProxy *)s)->real_eng, d, a, b, c, v, l, n, i, r); }
static SLresult eng_CreateListener(SLEngineItf s, SLObjectItf *d, SLuint32 n, const SLInterfaceID *i, const SLboolean *r) { return (*((EngineItfProxy *)s)->real_eng)->CreateListener(((EngineItfProxy *)s)->real_eng, d, n, i, r); }
static SLresult eng_Create3D(SLEngineItf s, SLObjectItf *d, SLuint32 n, const SLInterfaceID *i, const SLboolean *r) { return (*((EngineItfProxy *)s)->real_eng)->Create3DGroup(((EngineItfProxy *)s)->real_eng, d, n, i, r); }
static SLresult eng_CreateOutputMix(SLEngineItf s, SLObjectItf *d, SLuint32 n, const SLInterfaceID *i, const SLboolean *r) {
    SLInterfaceID realIds[16];
    const SLInterfaceID *useIds = i;
    if (i && n > 0 && n <= 16) {
        for (SLuint32 k = 0; k < n; k++) realIds[k] = translate_iid(i[k]);
        useIds = realIds;
    }
    return (*((EngineItfProxy *)s)->real_eng)->CreateOutputMix(((EngineItfProxy *)s)->real_eng, d, n, useIds, r);
}
static SLresult eng_CreateMeta(SLEngineItf s, SLObjectItf *d, SLDataSource *src, SLuint32 n, const SLInterfaceID *i, const SLboolean *r) { return (*((EngineItfProxy *)s)->real_eng)->CreateMetadataExtractor(((EngineItfProxy *)s)->real_eng, d, src, n, i, r); }
static SLresult eng_CreateExt(SLEngineItf s, SLObjectItf *d, void *p, SLuint32 id, SLuint32 n, const SLInterfaceID *i, const SLboolean *r) { return (*((EngineItfProxy *)s)->real_eng)->CreateExtensionObject(((EngineItfProxy *)s)->real_eng, d, p, id, n, i, r); }
static SLresult eng_QueryNumIf(SLEngineItf s, SLuint32 id, SLuint32 *n) { return (*((EngineItfProxy *)s)->real_eng)->QueryNumSupportedInterfaces(((EngineItfProxy *)s)->real_eng, id, n); }
static SLresult eng_QueryIf(SLEngineItf s, SLuint32 id, SLuint32 idx, SLInterfaceID *i) { return (*((EngineItfProxy *)s)->real_eng)->QuerySupportedInterfaces(((EngineItfProxy *)s)->real_eng, id, idx, i); }
static SLresult eng_QueryNumExt(SLEngineItf s, SLuint32 *n) { return (*((EngineItfProxy *)s)->real_eng)->QueryNumSupportedExtensions(((EngineItfProxy *)s)->real_eng, n); }
static SLresult eng_QueryExt(SLEngineItf s, SLuint32 idx, SLchar *nm, SLint16 *len) { return (*((EngineItfProxy *)s)->real_eng)->QuerySupportedExtension(((EngineItfProxy *)s)->real_eng, idx, nm, len); }
static SLresult eng_IsExt(SLEngineItf s, const SLchar *nm, SLboolean *sup) { return (*((EngineItfProxy *)s)->real_eng)->IsExtensionSupported(((EngineItfProxy *)s)->real_eng, nm, sup); }

static SLresult eng_CreateAudioPlayer(SLEngineItf self, SLObjectItf *pPlayer,
                                      SLDataSource *pAudioSrc, SLDataSink *pAudioSnk,
                                      SLuint32 numInterfaces, const SLInterfaceID *pInterfaceIds,
                                      const SLboolean *pInterfaceRequired) {
    EngineItfProxy *e = (EngineItfProxy *)self;
    SLInterfaceID realIds[16];
    const SLInterfaceID *useIds = pInterfaceIds;
    if (pInterfaceIds && numInterfaces > 0 && numInterfaces <= 16) {
        for (SLuint32 i = 0; i < numInterfaces; i++) realIds[i] = translate_iid(pInterfaceIds[i]);
        useIds = realIds;
    }
    if (pAudioSrc && pAudioSrc->pFormat && *(const SLuint32 *)pAudioSrc->pFormat == SL_ANDROID_DATAFORMAT_PCM_EX) {
        const SLAndroidDataFormat_PCM_EX *ex = (const SLAndroidDataFormat_PCM_EX *)pAudioSrc->pFormat;
        SLDataFormat_PCM pcm16;
        pcm16.formatType = SL_DATAFORMAT_PCM;
        pcm16.numChannels = ex->numChannels;
        pcm16.samplesPerSec = ex->sampleRate;
        pcm16.bitsPerSample = SL_PCMSAMPLEFORMAT_FIXED_16;
        pcm16.containerSize = SL_PCMSAMPLEFORMAT_FIXED_16;
        pcm16.channelMask = (ex->channelMask == 0 || (ex->channelMask & 0x80000000u))
            ? ((ex->numChannels == 1) ? SL_SPEAKER_FRONT_CENTER : (SL_SPEAKER_FRONT_LEFT | SL_SPEAKER_FRONT_RIGHT))
            : ex->channelMask;
        pcm16.endianness = SL_BYTEORDER_LITTLEENDIAN;
        SLDataSource src16;
        src16.pLocator = pAudioSrc->pLocator;
        src16.pFormat = &pcm16;

        SLObjectItf real_player = NULL;
        SLresult r = (*e->real_eng)->CreateAudioPlayer(e->real_eng, &real_player, &src16, pAudioSnk,
                                                       numInterfaces, useIds, pInterfaceRequired);
        if (r != SL_RESULT_SUCCESS && numInterfaces > 0 && numInterfaces <= 16 && pInterfaceRequired) {
            SLboolean optReq[16];
            for (SLuint32 i = 0; i < numInterfaces; i++) optReq[i] = 0;
            r = (*e->real_eng)->CreateAudioPlayer(e->real_eng, &real_player, &src16, pAudioSnk,
                                                  numInterfaces, useIds, optReq);
        }
        if (r != SL_RESULT_SUCCESS) {
            __android_log_print(ANDROID_LOG_ERROR, "OpenKKES",
                "CreateAudioPlayer(PCM_EX ch=%u rate=%u nif=%u) failed: r=%u",
                (unsigned)pcm16.numChannels, (unsigned)pcm16.samplesPerSec,
                (unsigned)numInterfaces, (unsigned)r);
            return r;
        }
        PlayerObjProxy *pp = (PlayerObjProxy *)calloc(1, sizeof(PlayerObjProxy));
        if (!pp) { (*real_player)->Destroy(real_player); return SL_RESULT_MEMORY_FAILURE; }
        pp->vtable = &kPlayerObjVtable;
        pp->real_obj = real_player;
        pp->is_float = (ex->representation == SL_ANDROID_PCM_REPRESENTATION_FLOAT);
        *pPlayer = (SLObjectItf)&pp->vtable;
        return SL_RESULT_SUCCESS;
    }
    SLObjectItf real_player = NULL;
    SLresult r = (*e->real_eng)->CreateAudioPlayer(e->real_eng, &real_player, pAudioSrc, pAudioSnk,
                                                   numInterfaces, useIds, pInterfaceRequired);
    if (r != SL_RESULT_SUCCESS && numInterfaces > 0 && numInterfaces <= 16 && pInterfaceRequired) {
        SLboolean optReq[16];
        for (SLuint32 i = 0; i < numInterfaces; i++) optReq[i] = 0;
        r = (*e->real_eng)->CreateAudioPlayer(e->real_eng, &real_player, pAudioSrc, pAudioSnk,
                                              numInterfaces, useIds, optReq);
    }
    if (r != SL_RESULT_SUCCESS) {
        __android_log_print(ANDROID_LOG_ERROR, "OpenKKES",
            "CreateAudioPlayer(PCM nif=%u) failed: r=%u", (unsigned)numInterfaces, (unsigned)r);
        return r;
    }
    PlayerObjProxy *pp = (PlayerObjProxy *)calloc(1, sizeof(PlayerObjProxy));
    if (!pp) { (*real_player)->Destroy(real_player); return SL_RESULT_MEMORY_FAILURE; }
    pp->vtable = &kPlayerObjVtable;
    pp->real_obj = real_player;
    pp->is_float = 0;
    *pPlayer = (SLObjectItf)&pp->vtable;
    return SL_RESULT_SUCCESS;
}

static const struct SLEngineItf_ kEngineItfVtable = {
    eng_CreateLED, eng_CreateVibra, eng_CreateAudioPlayer, eng_CreateRecorder,
    eng_CreateMidi, eng_CreateListener, eng_Create3D, eng_CreateOutputMix,
    eng_CreateMeta, eng_CreateExt, eng_QueryNumIf, eng_QueryIf,
    eng_QueryNumExt, eng_QueryExt, eng_IsExt
};

/* ---------- Engine SLObjectItf Proxy ---------- */
typedef struct {
    const struct SLObjectItf_ *vtable;
    SLObjectItf real_obj;
    EngineItfProxy eng_proxy;
    int eng_init;
} EngineObjProxy;

static SLresult eobj_Realize(SLObjectItf s, SLboolean a) { return (*((EngineObjProxy *)s)->real_obj)->Realize(((EngineObjProxy *)s)->real_obj, a); }
static SLresult eobj_Resume(SLObjectItf s, SLboolean a) { return (*((EngineObjProxy *)s)->real_obj)->Resume(((EngineObjProxy *)s)->real_obj, a); }
static SLresult eobj_GetState(SLObjectItf s, SLuint32 *st) { return (*((EngineObjProxy *)s)->real_obj)->GetState(((EngineObjProxy *)s)->real_obj, st); }
static SLresult eobj_RegisterCallback(SLObjectItf s, slObjectCallback cb, void *ctx) { return (*((EngineObjProxy *)s)->real_obj)->RegisterCallback(((EngineObjProxy *)s)->real_obj, cb, ctx); }
static void eobj_AbortAsync(SLObjectItf s) { (*((EngineObjProxy *)s)->real_obj)->AbortAsyncOperation(((EngineObjProxy *)s)->real_obj); }
static SLresult eobj_SetPrio(SLObjectItf s, SLint32 p, SLboolean pr) { return (*((EngineObjProxy *)s)->real_obj)->SetPriority(((EngineObjProxy *)s)->real_obj, p, pr); }
static SLresult eobj_GetPrio(SLObjectItf s, SLint32 *p, SLboolean *pr) { return (*((EngineObjProxy *)s)->real_obj)->GetPriority(((EngineObjProxy *)s)->real_obj, p, pr); }
static SLresult eobj_SetLoss(SLObjectItf s, SLint16 n, SLInterfaceID *i, SLboolean e) { return (*((EngineObjProxy *)s)->real_obj)->SetLossOfControlInterfaces(((EngineObjProxy *)s)->real_obj, n, i, e); }

static SLresult eobj_GetInterface(SLObjectItf s, const SLInterfaceID iid, void *pItf) {
    EngineObjProxy *p = (EngineObjProxy *)s;
    void *real_itf = NULL;
    SLInterfaceID real_iid = translate_iid(iid);
    SLresult r = (*p->real_obj)->GetInterface(p->real_obj, real_iid, &real_itf);
    if (r != SL_RESULT_SUCCESS) return r;
    if (iid_eq(real_iid, SL_IID_ENGINE)) {
        p->eng_proxy.vtable = &kEngineItfVtable;
        p->eng_proxy.real_eng = (SLEngineItf)real_itf;
        p->eng_init = 1;
        *(SLEngineItf *)pItf = (SLEngineItf)&p->eng_proxy.vtable;
        return SL_RESULT_SUCCESS;
    }
    *(void **)pItf = real_itf;
    return SL_RESULT_SUCCESS;
}

static void eobj_Destroy(SLObjectItf s) {
    EngineObjProxy *p = (EngineObjProxy *)s;
    if (!p) return;
    if (p->real_obj) (*p->real_obj)->Destroy(p->real_obj);
    free(p);
}

static const struct SLObjectItf_ kEngineObjVtable = {
    eobj_Realize, eobj_Resume, eobj_GetState, eobj_GetInterface,
    eobj_RegisterCallback, eobj_AbortAsync, eobj_Destroy,
    eobj_SetPrio, eobj_GetPrio, eobj_SetLoss
};

SLresult slCreateEngine(SLObjectItf *pEngine, SLuint32 numOptions, const SLEngineOption *pEngineOptions,
                        SLuint32 numInterfaces, const SLInterfaceID *pInterfaceIds,
                        const SLboolean *pInterfaceRequired) {
    ensure_sles();
    if (!g_real_slCreateEngine) {
        __android_log_print(ANDROID_LOG_ERROR, "OpenKKES", "slCreateEngine: real libOpenSLES.so unavailable");
        return SL_RESULT_INTERNAL_ERROR;
    }
    SLInterfaceID realIds[16];
    const SLInterfaceID *useIds = pInterfaceIds;
    if (pInterfaceIds && numInterfaces > 0 && numInterfaces <= 16) {
        for (SLuint32 k = 0; k < numInterfaces; k++) realIds[k] = translate_iid(pInterfaceIds[k]);
        useIds = realIds;
    }
    SLObjectItf real_eng = NULL;
    SLresult r = g_real_slCreateEngine(&real_eng, numOptions, pEngineOptions,
                                       numInterfaces, useIds, pInterfaceRequired);
    if (r != SL_RESULT_SUCCESS) {
        __android_log_print(ANDROID_LOG_ERROR, "OpenKKES", "real slCreateEngine failed: r=%u", (unsigned)r);
        return r;
    }
    EngineObjProxy *ep = (EngineObjProxy *)calloc(1, sizeof(EngineObjProxy));
    if (!ep) { (*real_eng)->Destroy(real_eng); return SL_RESULT_MEMORY_FAILURE; }
    ep->vtable = &kEngineObjVtable;
    ep->real_obj = real_eng;
    *pEngine = (SLObjectItf)&ep->vtable;
    return SL_RESULT_SUCCESS;
}
'''

LIBEGL_ICS_C = r'''
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <dlfcn.h>
#include <pthread.h>
#include <sys/system_properties.h>
#include <android/log.h>

typedef void *EGLDisplay;
typedef void *EGLConfig;
typedef void *EGLContext;
typedef void *EGLSurface;
typedef int32_t EGLint;
typedef unsigned int EGLBoolean;
typedef unsigned int EGLenum;

#define EGL_FALSE 0
#define EGL_TRUE 1
#define EGL_NO_CONTEXT ((EGLContext)0)
#define EGL_NO_SURFACE ((EGLSurface)0)
#define EGL_NONE 0x3038
#define EGL_CONFIG_ID 0x3028
#define EGL_EXTENSIONS 0x3055
#define EGL_HEIGHT 0x3056
#define EGL_WIDTH 0x3057
#define EGL_CONTEXT_CLIENT_VERSION 0x3098

typedef EGLContext (*fn_eglCreateContext)(EGLDisplay, EGLConfig, EGLContext, const EGLint *);
typedef EGLSurface (*fn_eglCreateWindowSurface)(EGLDisplay, EGLConfig, void *, const EGLint *);
typedef EGLBoolean (*fn_eglMakeCurrent)(EGLDisplay, EGLSurface, EGLSurface, EGLContext);
typedef const char *(*fn_eglQueryString)(EGLDisplay, EGLint);
typedef void *(*fn_eglGetProcAddress)(const char *);
typedef EGLBoolean (*fn_eglQueryContext)(EGLDisplay, EGLContext, EGLint, EGLint *);
typedef EGLBoolean (*fn_eglQuerySurface)(EGLDisplay, EGLSurface, EGLint, EGLint *);
typedef EGLBoolean (*fn_eglChooseConfig)(EGLDisplay, const EGLint *, EGLConfig *, EGLint, EGLint *);
typedef EGLSurface (*fn_eglCreatePbufferSurface)(EGLDisplay, EGLConfig, const EGLint *);
typedef EGLBoolean (*fn_eglGetConfigAttrib)(EGLDisplay, EGLConfig, EGLint, EGLint *);
typedef EGLint (*fn_eglGetError)(void);

static pthread_mutex_t g_egl_lock = PTHREAD_MUTEX_INITIALIZER;
static void *g_real_egl = NULL;
static void *g_real_gles2 = NULL;
static fn_eglCreateContext g_real_CreateContext = NULL;
static fn_eglCreateWindowSurface g_real_CreateWindowSurface = NULL;
static fn_eglMakeCurrent g_real_MakeCurrent = NULL;
static fn_eglQueryString g_real_QueryString = NULL;
static fn_eglGetProcAddress g_real_GetProcAddress = NULL;
static fn_eglQueryContext g_real_QueryContext = NULL;
static fn_eglQuerySurface g_real_QuerySurface = NULL;
static fn_eglChooseConfig g_real_ChooseConfig = NULL;
static fn_eglCreatePbufferSurface g_real_CreatePbufferSurface = NULL;
static fn_eglGetConfigAttrib g_real_GetConfigAttrib = NULL;
static fn_eglGetError g_real_GetError = NULL;
static int g_sdk_int = 0;
static int g_gles_ver = 0;
static char *g_filtered_client_exts = NULL;
static char *g_filtered_dpy_exts = NULL;

static int is_legacy_gles2(void) {
    /* 0x20000 (131072) = GLES 2.0 (Adreno 200/220/225, Mali-400, SGX); 0x30000 (196608) = GLES 3.0+ */
    return (g_gles_ver > 0 && g_gles_ver < 0x30000);
}

static int needs_legacy_egl_guards(void) {
    return (g_sdk_int > 0 && g_sdk_int < 21) || is_legacy_gles2();
}

static int block_gles3(void) {
    return (g_sdk_int > 0 && g_sdk_int < 19) || is_legacy_gles2();
}

#define MAX_PBUF_CACHE 16
typedef struct {
    EGLDisplay dpy;
    EGLint cfg_id;
    EGLSurface surf;
} ics_pbuf_entry_t;
static ics_pbuf_entry_t g_pbuf_cache[MAX_PBUF_CACHE];
static int g_pbuf_cache_n = 0;

static void ensure_real_egl(void) {
    if (__builtin_expect(g_real_MakeCurrent != NULL, 1)) return;
    pthread_mutex_lock(&g_egl_lock);
    if (!g_real_MakeCurrent) {
        char buf[32] = {0};
        if (__system_property_get("ro.build.version.sdk", buf) > 0) {
            g_sdk_int = atoi(buf);
        }
        buf[0] = '\0';
        if (__system_property_get("ro.opengles.version", buf) > 0) {
            g_gles_ver = (int)strtol(buf, NULL, 0);
        }
        /* Use soname first so Android 7.0+ (API 24+) linker namespaces allow loading public NDK libEGL/libGLESv2! */
        g_real_gles2 = dlopen("libGLESv2.so", RTLD_LAZY);
        if (!g_real_gles2) g_real_gles2 = dlopen("/system/lib/libGLESv2.so", RTLD_LAZY);
        g_real_egl = dlopen("libEGL.so", RTLD_LAZY);
        if (!g_real_egl) g_real_egl = dlopen("/system/lib/libEGL.so", RTLD_LAZY);
        if (g_real_egl) {
            g_real_CreateContext = (fn_eglCreateContext)dlsym(g_real_egl, "eglCreateContext");
            g_real_CreateWindowSurface = (fn_eglCreateWindowSurface)dlsym(g_real_egl, "eglCreateWindowSurface");
            g_real_MakeCurrent = (fn_eglMakeCurrent)dlsym(g_real_egl, "eglMakeCurrent");
            g_real_QueryString = (fn_eglQueryString)dlsym(g_real_egl, "eglQueryString");
            g_real_GetProcAddress = (fn_eglGetProcAddress)dlsym(g_real_egl, "eglGetProcAddress");
            g_real_QueryContext = (fn_eglQueryContext)dlsym(g_real_egl, "eglQueryContext");
            g_real_QuerySurface = (fn_eglQuerySurface)dlsym(g_real_egl, "eglQuerySurface");
            g_real_ChooseConfig = (fn_eglChooseConfig)dlsym(g_real_egl, "eglChooseConfig");
            g_real_CreatePbufferSurface = (fn_eglCreatePbufferSurface)dlsym(g_real_egl, "eglCreatePbufferSurface");
            g_real_GetConfigAttrib = (fn_eglGetConfigAttrib)dlsym(g_real_egl, "eglGetConfigAttrib");
            g_real_GetError = (fn_eglGetError)dlsym(g_real_egl, "eglGetError");
        }
    }
    pthread_mutex_unlock(&g_egl_lock);
}

static EGLSurface get_fallback_pbuffer(EGLDisplay dpy, EGLContext ctx) {
    pthread_mutex_lock(&g_egl_lock);
    EGLint cfg_id = 0;
    if (g_real_QueryContext && ctx) {
        g_real_QueryContext(dpy, ctx, EGL_CONFIG_ID, &cfg_id);
    }
    for (int i = 0; i < g_pbuf_cache_n; i++) {
        if (g_pbuf_cache[i].dpy == dpy && g_pbuf_cache[i].cfg_id == cfg_id && g_pbuf_cache[i].surf) {
            EGLSurface s = g_pbuf_cache[i].surf;
            pthread_mutex_unlock(&g_egl_lock);
            return s;
        }
    }
    EGLSurface s = EGL_NO_SURFACE;
    if (g_real_ChooseConfig && g_real_CreatePbufferSurface) {
        if (cfg_id > 0) {
            EGLint cattr[3] = { EGL_CONFIG_ID, cfg_id, EGL_NONE };
            EGLConfig cfg = NULL;
            EGLint num = 0;
            if (g_real_ChooseConfig(dpy, cattr, &cfg, 1, &num) && num > 0 && cfg) {
                EGLint pattr[5] = { EGL_WIDTH, 1, EGL_HEIGHT, 1, EGL_NONE };
                s = g_real_CreatePbufferSurface(dpy, cfg, pattr);
            }
        }
        if (!s) {
            EGLint cattr[1] = { EGL_NONE };
            EGLConfig cfg = NULL;
            EGLint num = 0;
            if (g_real_ChooseConfig(dpy, cattr, &cfg, 1, &num) && num > 0 && cfg) {
                EGLint pattr[5] = { EGL_WIDTH, 1, EGL_HEIGHT, 1, EGL_NONE };
                s = g_real_CreatePbufferSurface(dpy, cfg, pattr);
            }
        }
    }
    if (s && g_pbuf_cache_n < MAX_PBUF_CACHE) {
        g_pbuf_cache[g_pbuf_cache_n].dpy = dpy;
        g_pbuf_cache[g_pbuf_cache_n].cfg_id = cfg_id;
        g_pbuf_cache[g_pbuf_cache_n].surf = s;
        g_pbuf_cache_n++;
    }
    pthread_mutex_unlock(&g_egl_lock);
    return s;
}

EGLContext eglCreateContext(EGLDisplay dpy, EGLConfig config, EGLContext share_context, const EGLint *attrib_list) {
    ensure_real_egl();
    if (!g_real_CreateContext) return EGL_NO_CONTEXT;
    int req_ver = 1;
    int extra_attrs = 0;
    if (attrib_list) {
        for (int i = 0; attrib_list[i] != EGL_NONE; i += 2) {
            if (attrib_list[i] == EGL_CONTEXT_CLIENT_VERSION) {
                req_ver = attrib_list[i + 1];
            } else {
                extra_attrs = 1;
            }
        }
    }
    if (block_gles3() && req_ver >= 3) {
        return EGL_NO_CONTEXT;
    }
    EGLContext ctx = g_real_CreateContext(dpy, config, share_context, attrib_list);
    if (!ctx && extra_attrs && needs_legacy_egl_guards()) {
        EGLint min_attr[3] = { EGL_CONTEXT_CLIENT_VERSION, req_ver > 0 ? req_ver : 2, EGL_NONE };
        ctx = g_real_CreateContext(dpy, config, share_context, min_attr);
    }
    if (!ctx) {
        __android_log_print(ANDROID_LOG_ERROR, "IcsEGL",
            "eglCreateContext(api=%d, gles=0x%x, ver=%d, cfg=%p, share=%p) failed (err=0x%x)",
            g_sdk_int, g_gles_ver, req_ver, config, share_context, g_real_GetError ? g_real_GetError() : 0);
    }
    return ctx;
}

EGLSurface eglCreateWindowSurface(EGLDisplay d, EGLConfig c, void *w, const EGLint *al) {
    ensure_real_egl();
    if (!g_real_CreateWindowSurface) return NULL;
    EGLSurface s = g_real_CreateWindowSurface(d, c, w, al);
    if (!s && al != NULL) {
        /* Legacy/vendor EGL drivers may reject EGL_GL_COLORSPACE_KHR / EGL_RECORDABLE_ANDROID with EGL_BAD_ATTRIBUTE */
        s = g_real_CreateWindowSurface(d, c, w, NULL);
    }
    if (!s) {
        EGLint cid = -1, r = -1, g = -1, b = -1, a = -1;
        if (g_real_GetConfigAttrib && c) {
            g_real_GetConfigAttrib(d, c, EGL_CONFIG_ID, &cid);
            g_real_GetConfigAttrib(d, c, 0x3024 /*RED*/, &r);
            g_real_GetConfigAttrib(d, c, 0x3023 /*GREEN*/, &g);
            g_real_GetConfigAttrib(d, c, 0x3022 /*BLUE*/, &b);
            g_real_GetConfigAttrib(d, c, 0x3021 /*ALPHA*/, &a);
        }
        __android_log_print(ANDROID_LOG_ERROR, "IcsEGL",
            "eglCreateWindowSurface(cfg=%p id=%d rgba=%d%d%d%d win=%p) failed (err=0x%x)",
            c, cid, r, g, b, a, w, g_real_GetError ? g_real_GetError() : 0);
    }
    return s;
}

EGLBoolean eglMakeCurrent(EGLDisplay dpy, EGLSurface draw, EGLSurface read, EGLContext ctx) {
    ensure_real_egl();
    if (!g_real_MakeCurrent) return EGL_FALSE;
    if (needs_legacy_egl_guards() && ctx != EGL_NO_CONTEXT &&
        (draw == EGL_NO_SURFACE || read == EGL_NO_SURFACE)) {
        EGLSurface pb = get_fallback_pbuffer(dpy, ctx);
        if (pb != EGL_NO_SURFACE) {
            if (draw == EGL_NO_SURFACE) draw = pb;
            if (read == EGL_NO_SURFACE) read = pb;
        }
    }
    EGLBoolean ok = g_real_MakeCurrent(dpy, draw, read, ctx);
    if (!ok) {
        EGLint dcfg = -1, rcfg = -1, ccfg = -1;
        if (g_real_QuerySurface && draw) g_real_QuerySurface(dpy, draw, EGL_CONFIG_ID, &dcfg);
        if (g_real_QuerySurface && read) g_real_QuerySurface(dpy, read, EGL_CONFIG_ID, &rcfg);
        if (g_real_QueryContext && ctx) g_real_QueryContext(dpy, ctx, EGL_CONFIG_ID, &ccfg);
        __android_log_print(ANDROID_LOG_ERROR, "IcsEGL",
            "eglMakeCurrent(dpy=%p, draw=%p(cfg=%d), read=%p(cfg=%d), ctx=%p(cfg=%d)) failed (err=0x%x)",
            dpy, draw, dcfg, read, rcfg, ctx, ccfg, g_real_GetError ? g_real_GetError() : 0);
    }
    return ok;
}

static void strip_ext_token(char *buf, const char *tok) {
    size_t tlen = strlen(tok);
    char *p = buf;
    while ((p = strstr(p, tok)) != NULL) {
        int start_ok = (p == buf || p[-1] == ' ');
        int end_ok = (p[tlen] == '\0' || p[tlen] == ' ');
        if (start_ok && end_ok) {
            char *after = p + tlen;
            if (*after == ' ') after++;
            memmove(p, after, strlen(after) + 1);
        } else {
            p += tlen;
        }
    }
}

const char *eglQueryString(EGLDisplay dpy, EGLint name) {
    ensure_real_egl();
    if (!g_real_QueryString) return NULL;
    const char *res = g_real_QueryString(dpy, name);
    if (res && name == EGL_EXTENSIONS && needs_legacy_egl_guards()) {
        pthread_mutex_lock(&g_egl_lock);
        char **slot = (dpy == NULL) ? &g_filtered_client_exts : &g_filtered_dpy_exts;
        if (!*slot) {
            size_t len = strlen(res);
            char *copy = (char *)malloc(len + 1);
            if (copy) {
                memcpy(copy, res, len + 1);
                /* Strip extensions that break or corrupt rendering on legacy GLES 2.0 GPUs
                 * (Mali-400 on Galaxy S3 / Galaxy J1 mini 5.1.1, Adreno 200/220/225 on ICS/JB)! */
                strip_ext_token(copy, "EGL_KHR_surfaceless_context");
                strip_ext_token(copy, "EGL_KHR_partial_update");
                strip_ext_token(copy, "EGL_KHR_swap_buffers_with_damage");
                strip_ext_token(copy, "EGL_EXT_swap_buffers_with_damage");
                strip_ext_token(copy, "EGL_EXT_buffer_age");
                strip_ext_token(copy, "EGL_ANDROID_front_buffer_auto_refresh");
                /* Guard Android 4.0-4.2 drivers (e.g. ICS x86 emulator) that advertise
                 * EGL_KHR_fence_sync without exporting eglCreateSyncKHR -> SIGSEGV at 0x0! */
                int sync_ok = g_real_GetProcAddress &&
                    g_real_GetProcAddress("eglCreateSyncKHR") != NULL &&
                    g_real_GetProcAddress("eglDestroySyncKHR") != NULL &&
                    g_real_GetProcAddress("eglClientWaitSyncKHR") != NULL;
                if (!sync_ok) {
                    strip_ext_token(copy, "EGL_KHR_fence_sync");
                    strip_ext_token(copy, "EGL_KHR_wait_sync");
                    strip_ext_token(copy, "EGL_ANDROID_native_fence_sync");
                }
                *slot = copy;
            }
        }
        const char *out = (*slot) ? *slot : res;
        pthread_mutex_unlock(&g_egl_lock);
        return out;
    }
    return res;
}

EGLBoolean eglChooseConfig(EGLDisplay d, const EGLint *al, EGLConfig *cfgs, EGLint sz, EGLint *num);

static int ends_with(const char *s, const char *suf) {
    size_t sl = strlen(s), fl = strlen(suf);
    return sl >= fl && strcmp(s + sl - fl, suf) == 0;
}

void *eglGetProcAddress(const char *procname) {
    ensure_real_egl();
    if (procname) {
        if (strcmp(procname, "eglCreateContext") == 0) return (void *)eglCreateContext;
        if (strcmp(procname, "eglCreateWindowSurface") == 0) return (void *)eglCreateWindowSurface;
        if (strcmp(procname, "eglMakeCurrent") == 0) return (void *)eglMakeCurrent;
        if (strcmp(procname, "eglQueryString") == 0) return (void *)eglQueryString;
        if (strcmp(procname, "eglChooseConfig") == 0) return (void *)eglChooseConfig;
        if (block_gles3() && procname[0] == 'g' && procname[1] == 'l') {
            /* Do NOT call dlsym(RTLD_DEFAULT, ...): on Android 4.4 KitKat linker,
               RTLD_DEFAULT scans soinfo entries with nbucket==0 -> SIGFPE divide-by-zero! */
            void *sym = g_real_gles2 ? dlsym(g_real_gles2, procname) : NULL;
            if (sym) return sym;
            if (!ends_with(procname, "OES") && !ends_with(procname, "EXT") &&
                !ends_with(procname, "KHR") && !ends_with(procname, "NV") &&
                !ends_with(procname, "QCOM") && !ends_with(procname, "IMG") &&
                !ends_with(procname, "ARM")) {
                return NULL;
            }
        }
    }
    return g_real_GetProcAddress ? g_real_GetProcAddress(procname) : NULL;
}

/* Explicit EGL 1.4 forwarders: Android 4.0-4.2 Bionic dlsym(handle, sym) does NOT
   search DT_NEEDED libraries, so libEGL_ics.so must directly export all EGL 1.4 symbols! */
#define EGL_FWD(ret, name, params, args, defret) \
    ret name params { \
        ensure_real_egl(); \
        typedef ret (*fn_t) params; \
        static fn_t fn = NULL; \
        if (!fn && g_real_egl) fn = (fn_t)dlsym(g_real_egl, #name); \
        return fn ? fn args : (defret); \
    }

EGL_FWD(EGLint, eglGetError, (void), (), 0x3000)
EGL_FWD(EGLDisplay, eglGetDisplay, (void *nd), (nd), NULL)
EGL_FWD(EGLBoolean, eglInitialize, (EGLDisplay d, EGLint *maj, EGLint *min), (d, maj, min), EGL_FALSE)
EGL_FWD(EGLBoolean, eglTerminate, (EGLDisplay d), (d), EGL_FALSE)
EGL_FWD(EGLBoolean, eglGetConfigs, (EGLDisplay d, EGLConfig *cfgs, EGLint sz, EGLint *num), (d, cfgs, sz, num), EGL_FALSE)
EGLBoolean eglChooseConfig(EGLDisplay d, const EGLint *al, EGLConfig *cfgs, EGLint sz, EGLint *num) {
    ensure_real_egl();
    if (!g_real_ChooseConfig) return EGL_FALSE;
    EGLBoolean ok = g_real_ChooseConfig(d, al, cfgs, sz, num);
    if (needs_legacy_egl_guards() && (!ok || (num && *num == 0))) {
        static const EGLint kFallback8888[] = {
            0x3040, 0x0004, /* EGL_RENDERABLE_TYPE = EGL_OPENGL_ES2_BIT */
            0x3033, 0x0004, /* EGL_SURFACE_TYPE = EGL_WINDOW_BIT */
            0x3024, 8,      /* EGL_RED_SIZE */
            0x3023, 8,      /* EGL_GREEN_SIZE */
            0x3022, 8,      /* EGL_BLUE_SIZE */
            0x3021, 8,      /* EGL_ALPHA_SIZE */
            EGL_NONE
        };
        ok = g_real_ChooseConfig(d, kFallback8888, cfgs, sz, num);
        if (!ok || (num && *num == 0)) {
            /* Secondary RGB565 fallback for ancient Adreno 200 / PowerVR SGX ICS drivers */
            static const EGLint kFallback565[] = {
                0x3040, 0x0004, /* EGL_RENDERABLE_TYPE = EGL_OPENGL_ES2_BIT */
                0x3033, 0x0004, /* EGL_SURFACE_TYPE = EGL_WINDOW_BIT */
                0x3024, 5,      /* EGL_RED_SIZE */
                0x3023, 6,      /* EGL_GREEN_SIZE */
                0x3022, 5,      /* EGL_BLUE_SIZE */
                EGL_NONE
            };
            ok = g_real_ChooseConfig(d, kFallback565, cfgs, sz, num);
        }
    }
    return ok;
}
EGL_FWD(EGLBoolean, eglGetConfigAttrib, (EGLDisplay d, EGLConfig c, EGLint a, EGLint *v), (d, c, a, v), EGL_FALSE)
EGL_FWD(EGLSurface, eglCreatePbufferSurface, (EGLDisplay d, EGLConfig c, const EGLint *al), (d, c, al), NULL)
EGL_FWD(EGLSurface, eglCreatePixmapSurface, (EGLDisplay d, EGLConfig c, void *p, const EGLint *al), (d, c, p, al), NULL)
EGL_FWD(EGLBoolean, eglDestroySurface, (EGLDisplay d, EGLSurface s), (d, s), EGL_FALSE)
EGL_FWD(EGLBoolean, eglQuerySurface, (EGLDisplay d, EGLSurface s, EGLint a, EGLint *v), (d, s, a, v), EGL_FALSE)
EGL_FWD(EGLBoolean, eglBindAPI, (EGLenum api), (api), EGL_FALSE)
EGL_FWD(EGLenum, eglQueryAPI, (void), (), 0x30A0)
EGL_FWD(EGLBoolean, eglWaitClient, (void), (), EGL_FALSE)
EGL_FWD(EGLBoolean, eglReleaseThread, (void), (), EGL_FALSE)
EGL_FWD(EGLSurface, eglCreatePbufferFromClientBuffer, (EGLDisplay d, EGLenum bt, void *buf, EGLConfig c, const EGLint *al), (d, bt, buf, c, al), NULL)
EGL_FWD(EGLBoolean, eglSurfaceAttrib, (EGLDisplay d, EGLSurface s, EGLint a, EGLint v), (d, s, a, v), EGL_FALSE)
EGL_FWD(EGLBoolean, eglBindTexImage, (EGLDisplay d, EGLSurface s, EGLint b), (d, s, b), EGL_FALSE)
EGL_FWD(EGLBoolean, eglReleaseTexImage, (EGLDisplay d, EGLSurface s, EGLint b), (d, s, b), EGL_FALSE)
EGL_FWD(EGLBoolean, eglSwapInterval, (EGLDisplay d, EGLint iv), (d, iv), EGL_FALSE)
EGL_FWD(EGLBoolean, eglDestroyContext, (EGLDisplay d, EGLContext c), (d, c), EGL_FALSE)
EGL_FWD(EGLContext, eglGetCurrentContext, (void), (), NULL)
EGL_FWD(EGLSurface, eglGetCurrentSurface, (EGLint r), (r), NULL)
EGL_FWD(EGLDisplay, eglGetCurrentDisplay, (void), (), NULL)
EGL_FWD(EGLBoolean, eglQueryContext, (EGLDisplay d, EGLContext c, EGLint a, EGLint *v), (d, c, a, v), EGL_FALSE)
EGL_FWD(EGLBoolean, eglWaitGL, (void), (), EGL_FALSE)
EGL_FWD(EGLBoolean, eglWaitNative, (EGLint e), (e), EGL_FALSE)
EGL_FWD(EGLBoolean, eglSwapBuffers, (EGLDisplay d, EGLSurface s), (d, s), EGL_FALSE)
EGL_FWD(EGLBoolean, eglCopyBuffers, (EGLDisplay d, EGLSurface s, void *t), (d, s, t), EGL_FALSE)
'''


def parse_elf_syms(path):
    d = open(path, "rb").read()
    e_shoff, = struct.unpack_from("<I", d, 32)
    e_shentsize, e_shnum = struct.unpack_from("<HH", d, 46)
    defined, undef = set(), {}
    for i in range(e_shnum):
        sh = struct.unpack_from("<IIIIIIIIII", d, e_shoff + i * e_shentsize)
        if sh[1] == 11:
            do, ds = sh[4], sh[5]
            so = struct.unpack_from("<IIIIIIIIII", d, e_shoff + sh[6] * e_shentsize)[4]
            for o in range(do, do + ds, 16):
                sn, sv, ss, si, sot, shn = struct.unpack_from("<IIIBBH", d, o)
                name = d[so + sn:d.index(b"\x00", so + sn)].decode("utf-8", "replace")
                if not name:
                    continue
                if shn != 0:
                    defined.add(name)
                else:
                    undef[name] = (si >> 4, si & 0xf)
    return defined, undef


def compile_so(c_src, c_name, so_name, extra_libs):
    c_path = os.path.join(PROJ, c_name)
    so_path = os.path.join(LIB_OUT, so_name)
    with open(c_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(c_src)

    cmd = [
        CLANG, "-shared", "-fPIC", "-O2", "-fno-builtin", "-Wall", "-Wextra",
        "-Wno-unused-parameter",
        "-nostartfiles", "-nodefaultlibs",
        f"-Wl,-soname,{so_name}",
        "-Wl,--hash-style=sysv",
        "-Wl,--no-undefined",
        "-o", so_path, c_path,
    ] + [os.path.join(KK_SYS, lib) for lib in extra_libs]
    print("Running:", " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.stdout:
        print(r.stdout)
    if r.stderr:
        print(r.stderr)
    assert r.returncode == 0, f"Failed compiling {so_name}"

    # Verify SysV DT_HASH and DT_NEEDED
    rd = subprocess.run([READELF, "-d", so_path], capture_output=True, text=True)
    print(f"=== {so_name} dynamic ===")
    for line in rd.stdout.splitlines():
        if any(k in line for k in ("NEEDED", "SONAME", "HASH", "REL", "INIT_ARRAY", "TEXTREL")):
            print(" ", line)
    assert "(HASH)" in rd.stdout, f"{so_name} missing SysV DT_HASH!"
    assert "TEXTREL" not in rd.stdout, f"{so_name} has TEXTREL!"
    return so_path


def main():
    print(f"=== Building KitKat API 19 native shims for ABI={ABI} -> {LIB_OUT} ===")
    aaudio_so = compile_so(LIBAAUDIO_C, "libaaudio_kk.c", "libaaudio.so",
                           ["libc.so", "libm.so", "libdl.so", "libandroid.so", "liblog.so"])
    mediandk_so = compile_so(LIBMEDIANDK_C, "libmediandk_kk.c", "libmediandk.so",
                             ["libc.so"])
    openkkes_so = compile_so(LIBOPENKKES_C, "libOpenKKES_kk.c", "libOpenKKES.so",
                             ["libc.so", "libdl.so", "liblog.so"])
    egl_ics_so = compile_so(LIBEGL_ICS_C, "libEGL_ics.c", "libEG_.so",
                            ["libc.so", "libdl.so", "liblog.so", "libEGL.so"])
    # Extract real libelements.so and patch DT_NEEDED libandroid.so -> libaaudio.so (which pulls in libandroid.so + all ICS shims!)
    import zipfile
    orig_apk = r"input\com.android.chrome_138.0.7204.179-720417920_minAPI26_maxAPI28(armeabi-v7a)(nodpi)_apkmirror.com.apk" if ABI == "armeabi-v7a" else r"input\com.android.chrome_138.0.7204.180-720418026_minAPI26_maxAPI28(x86)(nodpi)_apkmirror.com.apk"
    with zipfile.ZipFile(orig_apk, "r") as z:
        el_b = z.read(f"lib/{ABI}/libelements.so")
        el_b = el_b.replace(b"libandroid.so\x00", b"libaaudio.so\x00\x00", 1)
        open(os.path.join(LIB_OUT, "libelements.so"), "wb").write(el_b)
    print(f"  Patched real libelements.so (libandroid.so -> libaaudio.so) for ICS ({ABI})")

    # Full closure verification!
    kk_def = set()
    for lib in ["libc.so", "libm.so", "libdl.so", "libandroid.so", "liblog.so", "libjnigraphics.so", "libEGL.so", "libGLESv2.so", "libOpenSLES.so", "libz.so", "libstdc++.so"]:
        p = os.path.join(KK_SYS, lib)
        if os.path.exists(p):
            d, _ = parse_elf_syms(p)
            kk_def |= d

    for shim_name, shim_path in [("libaaudio.so", aaudio_so), ("libmediandk.so", mediandk_so), ("libOpenKKES.so", openkkes_so), ("libEG_.so", egl_ics_so)]:
        s_def, s_undef = parse_elf_syms(shim_path)
        bad = [k for k, (b, _) in s_undef.items() if b != 2 and k not in kk_def]
        print(f"[CHECK {shim_name}] exports={len(s_def)}, undef={len(s_undef)}, missing_on_kk={bad}")
        assert not bad, f"{shim_name} imports missing KitKat symbols: {bad}"
        kk_def |= s_def

    # 2. Check libmonochrome.so has ZERO missing strong symbols (if already unpacked for this ABI)
    mono_p = os.path.join(LIB_OUT, "libmonochrome.so")
    if os.path.exists(mono_p):
        _, mono_undef = parse_elf_syms(mono_p)
        mono_miss = sorted([k for k, (b, _) in mono_undef.items() if b != 2 and k not in kk_def])
        print(f"[CHECK libmonochrome.so] total_undef={len(mono_undef)}, missing_strong={len(mono_miss)}: {mono_miss}")
        assert not mono_miss, f"Still missing strong symbols in libmonochrome.so: {mono_miss}"
    print(f"SUCCESS! ZERO missing strong symbols across shims ({ABI}) on KitKat API 19!")


if __name__ == "__main__":
    main()
