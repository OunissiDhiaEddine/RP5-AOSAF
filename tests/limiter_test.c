/* Loads limiter.so as PipeWire would and checks it. Usage: limiter_test <limiter.so> */
#include <dlfcn.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct {
	unsigned long unique_id;
	const char *label;
	int properties;
	const char *name, *maker, *copyright;
	unsigned long port_count;
	const int *port_descriptors;
	const char *const *port_names;
	const void *port_range_hints;
	void *implementation_data;
	void *(*instantiate)(const void *, unsigned long);
	void (*connect_port)(void *, unsigned long, float *);
	void (*activate)(void *);
	void (*run)(void *, unsigned long);
	void *unused[3];
	void (*cleanup)(void *);
} Descriptor;

enum { N = 48000, DELAY = 72 };
static float in[2][N], out[2][N];

static void process(const Descriptor *d, float gain)
{
	float ceiling = -0.1f, release = 500.0f;
	float *ports[] = { in[0], in[1], out[0], out[1], &gain, &ceiling, &release };
	void *h = d->instantiate(d, 48000);
	d->activate(h);
	for (unsigned long at = 0, block = 1; at < N; at += block, block = block * 7 % 1021 + 1) {
		for (int p = 0; p < 7; p++)
			d->connect_port(h, p, p < 4 ? ports[p] + at : ports[p]);
		d->run(h, block < N - at ? block : N - at);
	}
	d->cleanup(h);
}

#define CHECK(x) do { if (!(x)) { printf("FAIL %s\n", #x); return 1; } } while (0)

int main(int argc, char **argv)
{
	void *lib = argc > 1 ? dlopen(argv[1], RTLD_NOW) : NULL;
	if (!lib) {
		printf("FAIL dlopen: %s\n", argc > 1 ? dlerror() : "no path");
		return 1;
	}
	const Descriptor *(*get)(unsigned long) = (const Descriptor *(*)(unsigned long))dlsym(lib, "ladspa_descriptor");
	const Descriptor *d = get(0);
	CHECK(d && d->port_count == 7 && !get(1));

	/* Quiet: only delay and gain. */
	for (int i = 0; i < N; i++) {
		in[0][i] = 0.05f * sinf(i * 0.05f);
		in[1][i] = 0.03f * sinf(i * 0.11f);
	}
	process(d, 6.0f);
	float worst = 0, gain = powf(10, 6.0f / 20);
	for (int i = DELAY; i < N; i++)
		worst = fmaxf(worst, fabsf(out[0][i] - gain * in[0][i - DELAY + 1]));
	CHECK(worst < 1e-5f);

	/* Loud, spiky and broken input: under the ceiling, channels stay linked. */
	srand(1);
	for (int i = 0; i < N; i++) {
		in[0][i] = (rand() / (float)RAND_MAX * 2 - 1) * (i % 5000 < 50 ? 4.0f : 0.4f);
		in[1][i] = in[0][i] / 2;
	}
	in[0][100] = in[1][100] = NAN;
	in[0][200] = in[1][200] = INFINITY;
	process(d, 15.0f);
	float peak = 0, spread = 0;
	for (int i = 0; i < N; i++) {
		CHECK(isfinite(out[0][i]) && isfinite(out[1][i]));
		peak = fmaxf(peak, fabsf(out[0][i]));
		spread = fmaxf(spread, fabsf(out[1][i] - out[0][i] / 2));
	}
	CHECK(peak <= powf(10, -0.1f / 20) + 1e-6f && peak > 0.9f);
	CHECK(spread < 1e-5f);
	puts("ok limiter");
	return 0;
}
