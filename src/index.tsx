import { callable, definePlugin, toaster } from "@decky/api";
import { PanelSection, PanelSectionRow, SliderField, ToggleField, staticClasses } from "@decky/ui";
import { useEffect, useRef, useState } from "react";

interface Status {
  supported: boolean;
  device: string | null;
  enabled: boolean;
  running: boolean;
  routed: boolean;
  speaker: string | null;
  loudness: number;
  loudness_min: number;
  loudness_max: number;
}

const getStatus = callable<[], Status>("get_status");
const setEnabled = callable<[enabled: boolean], Status>("set_enabled");
const setLoudness = callable<[value: number], Status>("set_loudness");

function describe(status: Status, busy: boolean): string {
  if (busy) return "Applying...";
  if (!status.enabled) return "Off. Speakers sound as shipped.";
  if (!status.running) return "On, but the filter is not running. Turn it off and on again.";
  if (!status.speaker) return "On. Waiting for the built-in speakers.";
  return status.routed ? "On. Stays on after a reboot." : "On, but not connected to the speakers yet.";
}

function Content() {
  const [status, setStatus] = useState<Status | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [level, setLevel] = useState<number | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  const apply = async (change: () => Promise<Status>) => {
    setBusy(true);
    setError(null);
    try {
      setStatus(await change());
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : String(reason);
      setError(message);
      toaster.toast({ title: "RP5 Speaker Tune", body: message });
      await getStatus().then(setStatus, () => undefined);
    } finally {
      setLevel(null);
      setBusy(false);
    }
  };

  useEffect(() => {
    getStatus().then(setStatus, (reason) => setError(String(reason)));
  }, []);

  const changeLoudness = (value: number) => {
    setLevel(value);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => void apply(() => setLoudness(value)), 700);
  };

  if (!status) {
    return <PanelSection><PanelSectionRow>{error ?? "Loading..."}</PanelSectionRow></PanelSection>;
  }
  if (!status.supported) {
    return (
      <PanelSection>
        <PanelSectionRow>
          Only the Retroid Pocket 5 and Flip 2 have a measured speaker curve, so there is nothing to apply here.
        </PanelSectionRow>
      </PanelSection>
    );
  }
  return (
    <PanelSection title={status.device ?? undefined}>
      <PanelSectionRow>
        <ToggleField
          label="Tune speakers"
          description={describe(status, busy)}
          checked={status.enabled}
          disabled={busy}
          onChange={(enabled) => void apply(() => setEnabled(enabled))}
        />
      </PanelSectionRow>
      {status.enabled && (
        <PanelSectionRow>
          <SliderField
            label="Loudness"
            description="Lower it if loud scenes sound squashed."
            value={level ?? status.loudness}
            min={status.loudness_min}
            max={status.loudness_max}
            step={1}
            valueSuffix=" dB"
            showValue
            disabled={busy}
            onChange={changeLoudness}
          />
        </PanelSectionRow>
      )}
      {error && <PanelSectionRow>{error}</PanelSectionRow>}
    </PanelSection>
  );
}

function SpeakerIcon() {
  return (
    <svg viewBox="0 0 24 24" width="1em" height="1em" fill="currentColor">
      <path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3a4.5 4.5 0 0 0-2.5-4v8a4.5 4.5 0 0 0 2.5-4zM14 3.2v2.1a7 7 0 0 1 0 13.4v2.1a9 9 0 0 0 0-17.6z" />
    </svg>
  );
}

export default definePlugin(() => ({
  name: "RP5 Speaker Tune",
  titleView: <div className={staticClasses.Title}>RP5 Speaker Tune</div>,
  content: <Content />,
  icon: <SpeakerIcon />,
}));
