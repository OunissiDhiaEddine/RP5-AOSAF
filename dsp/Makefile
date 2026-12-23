CC ?= cc
CFLAGS ?= -O3
OUT ?= ../bin/limiter.so

$(OUT): limiter.c
	mkdir -p $(dir $(OUT))
	$(CC) $(CFLAGS) -std=c11 -Wall -Wextra -Werror -fno-math-errno -fvisibility=hidden -fPIC -shared -o $@ $< -lm
