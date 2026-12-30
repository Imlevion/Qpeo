#include <stddef.h>
/* volatile stores provide the explicit clearing operation expected by talloc. */
void *rep_memset_explicit(void *ptr, int value, size_t count) {
    volatile unsigned char *p = ptr;
    for (size_t i = 0; i < count; ++i) p[i] = (unsigned char)value;
    return ptr;
}
