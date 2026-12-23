/* SPDX-License-Identifier: GPL-2.0-only
 *
 * Stereo-linked lookahead peak limiter, as a LADSPA plugin for PipeWire's
 * filter-chain. The output never exceeds the ceiling: the gain is the moving
 * average of a sliding minimum over the same window the audio is delayed by.
 *
 * The LADSPA ABI is declared here so that building needs only a C compiler.
 */
#include <math.h>
#include <stdlib.h>

typedef struct {
	int hints;
	float lower, upper;
} RangeHint;

typedef struct Descriptor {
	unsigned long unique_id;
	const char *label;
	int properties;
	const char *name, *maker, *copyright;
	unsigned long port_count;
	const int *port_descriptors;
	const char *const *port_names;
	const RangeHint *port_range_hints;
	void *implementation_data;
	void *(*instantiate)(const struct Descriptor *, unsigned long);
	void (*connect_port)(void *, unsigned long, float *);
	void (*activate)(void *);
	void (*run)(void *, unsigned long);
	void (*run_adding)(void *, unsigned long);
	void (*set_run_adding_gain)(void *, float);
	void (*deactivate)(void *);
	void (*cleanup)(void *);
} Descriptor;

enum { INPUT = 1, OUTPUT = 2, CONTROL = 4, AUDIO = 8 };
enum { BELOW = 1, ABOVE = 2, DEFAULT_MINIMUM = 0x40, DEFAULT_MAXIMUM = 0x140, DEFAULT_0 = 0x200 };
enum { IN_L, IN_R, OUT_L, OUT_R, GAIN, CEILING, RELEASE, N_PORTS };

#define LOOKAHEAD_SECONDS 0.0015
#define MAX_WINDOW 1024

typedef struct {
	float *port[N_PORTS];
	double rate;
	int window, pos;
	float delay[2][MAX_WINDOW];
	float wanted[MAX_WINDOW]; /* gain each delayed sample needs */
	float held[MAX_WINDOW];   /* sliding minimum with release, to average */
	float envelope;
} Limiter;

static void reset(void *handle)
{
	Limiter *s = handle;
	s->pos = 0;
	s->envelope = 1.0f;
	for (int i = 0; i < MAX_WINDOW; i++) {
		s->delay[0][i] = s->delay[1][i] = 0.0f;
		s->wanted[i] = s->held[i] = 1.0f;
	}
}

static void *instantiate(const Descriptor *d, unsigned long rate)
{
	(void)d;
	Limiter *s = calloc(1, sizeof(*s));
	if (!s)
		return NULL;
	s->rate = rate;
	s->window = (int)(rate * LOOKAHEAD_SECONDS);
	if (s->window < 1)
		s->window = 1;
	if (s->window > MAX_WINDOW)
		s->window = MAX_WINDOW;
	reset(s);
	return s;
}

static void connect_port(void *handle, unsigned long port, float *data)
{
	if (port < N_PORTS)
		((Limiter *)handle)->port[port] = data;
}

/* Also turns NaN into silence, so one bad sample cannot poison the state. */
static float sane(float x)
{
	return x > -1e6f && x < 1e6f ? x : 0.0f;
}

static float clampf(float x, float lo, float hi)
{
	return x >= lo ? (x <= hi ? x : hi) : lo;
}

static void run(void *handle, unsigned long frames)
{
	Limiter *s = handle;
	const float *in_l = s->port[IN_L], *in_r = s->port[IN_R];
	float *out_l = s->port[OUT_L], *out_r = s->port[OUT_R];
	const float gain = powf(10.0f, clampf(*s->port[GAIN], -24.0f, 24.0f) / 20.0f);
	const float ceiling = powf(10.0f, clampf(*s->port[CEILING], -24.0f, 0.0f) / 20.0f);
	const float release_s = clampf(*s->port[RELEASE], 1.0f, 5000.0f) / 1000.0f;
	const float release = 1.0f - expf(-1.0f / (release_s * (float)s->rate));
	const int n = s->window;

	for (unsigned long f = 0; f < frames; f++) {
		const float l = sane(in_l[f]) * gain, r = sane(in_r[f]) * gain;
		const float peak = fmaxf(fabsf(l), fabsf(r));

		s->wanted[s->pos] = peak > ceiling ? ceiling / peak : 1.0f;
		float lowest = 1.0f;
		for (int i = 0; i < n; i++)
			lowest = s->wanted[i] < lowest ? s->wanted[i] : lowest;

		s->envelope += (1.0f - s->envelope) * release;
		if (lowest < s->envelope)
			s->envelope = lowest;
		s->held[s->pos] = s->envelope;
		float sum = 0.0f;
		for (int i = 0; i < n; i++)
			sum += s->held[i];
		const float g = sum / (float)n;

		s->delay[0][s->pos] = l;
		s->delay[1][s->pos] = r;
		s->pos = s->pos + 1 == n ? 0 : s->pos + 1;
		/* Clamping only absorbs float rounding. */
		out_l[f] = clampf(s->delay[0][s->pos] * g, -ceiling, ceiling);
		out_r[f] = clampf(s->delay[1][s->pos] * g, -ceiling, ceiling);
	}
}

static const int port_descriptors[N_PORTS] = {
	INPUT | AUDIO, INPUT | AUDIO, OUTPUT | AUDIO, OUTPUT | AUDIO,
	INPUT | CONTROL, INPUT | CONTROL, INPUT | CONTROL,
};
static const char *const port_names[N_PORTS] = {
	"In L", "In R", "Out L", "Out R", "Gain (dB)", "Ceiling (dB)", "Release (ms)",
};
static const RangeHint port_hints[N_PORTS] = {
	[GAIN] = { BELOW | ABOVE | DEFAULT_0, -24.0f, 24.0f },
	[CEILING] = { BELOW | ABOVE | DEFAULT_MAXIMUM, -24.0f, 0.0f },
	[RELEASE] = { BELOW | ABOVE | DEFAULT_MINIMUM, 1.0f, 5000.0f },
};
static const Descriptor descriptor = {
	.unique_id = 0x525035,
	.label = "rp5_limiter",
	.name = "RP5 Speaker Tune limiter",
	.maker = "RP5 Speaker Tune contributors",
	.copyright = "GPL-2.0-only",
	.port_count = N_PORTS,
	.port_descriptors = port_descriptors,
	.port_names = port_names,
	.port_range_hints = port_hints,
	.instantiate = instantiate,
	.connect_port = connect_port,
	.activate = reset,
	.run = run,
	.cleanup = free,
};

__attribute__((visibility("default")))
const Descriptor *ladspa_descriptor(unsigned long index)
{
	return index == 0 ? &descriptor : NULL;
}
