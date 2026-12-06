import { useState } from "react";
import { useTranslation } from "react-i18next";

import {
  type Recording,
  type ReplaySpeed,
  useAnonymizeRecording,
  useDeleteRecording,
  useRecorder,
  useRecordings,
  useReplay,
  useSetRecorder,
  useStartReplay,
  useStopReplay,
} from "../../shared/api/queries";
import { formatDuration, formatSize } from "../../shared/lib/format";
import { Card } from "../../shared/ui/Card";

const SPEEDS: ReplaySpeed[] = ["1x", "10x", "instant"];
const button = "rounded-full border border-border px-3 py-1 text-[13px] disabled:opacity-50";

/** Settings > Developer: record games, replay them, anonymize and delete recordings. */
export function DeveloperCard() {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  return (
    <Card title={t("settings.developer.title")}>
      <details
        onToggle={(event) => {
          setOpen(event.currentTarget.open);
        }}
      >
        <summary className="cursor-pointer text-sm text-muted">
          {t("settings.developer.summary")}
        </summary>
        {open && (
          <div className="mt-3 grid gap-5">
            <RecorderSection />
            <RecordingsSection />
          </div>
        )}
      </details>
    </Card>
  );
}

function RecorderSection() {
  const { t } = useTranslation();
  const recorder = useRecorder();
  const toggle = useSetRecorder();
  const status = recorder.data;
  let note = t("settings.developer.recorder.loading");
  if (recorder.isError) note = t("settings.developer.recorder.error");
  else if (status?.forced === true) note = t("settings.developer.recorder.forced");
  else if (status?.file_name != null && status.since != null) {
    const since = new Date(status.since).toLocaleTimeString();
    note = t("settings.developer.recorder.recording", { file: status.file_name, since });
  } else if (status?.enabled === true) note = t("settings.developer.recorder.waiting");
  else if (status !== undefined) note = t("settings.developer.recorder.off");
  return (
    <section className="grid gap-1">
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={status?.enabled ?? false}
          disabled={status === undefined || status.forced || toggle.isPending}
          onChange={(event) => {
            toggle.mutate(event.target.checked);
          }}
        />
        {t("settings.developer.recorder.label")}
      </label>
      <p role="status" className="text-xs text-muted">
        {note}
      </p>
    </section>
  );
}

function RecordingsSection() {
  const { t } = useTranslation();
  const recordings = useRecordings();
  const [speed, setSpeed] = useState<ReplaySpeed>("10x");
  return (
    <section className="grid gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-sm font-semibold">{t("settings.developer.recordings.title")}</h3>
        <label className="ml-auto flex items-center gap-1.5 text-xs text-muted">
          {t("settings.developer.replay.speed")}
          <select
            value={speed}
            onChange={(event) => {
              setSpeed(event.target.value as ReplaySpeed);
            }}
            className="rounded-md border border-border bg-surface-2 px-1.5 py-0.5 text-text"
          >
            {SPEEDS.map((choice) => (
              <option key={choice} value={choice}>
                {t(`settings.developer.replay.speeds.${choice}`)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <ReplayStatus />
      {recordings.isPending && <p className="text-xs text-muted">{t("card.loading")}</p>}
      {recordings.isError && (
        <p className="text-xs text-warn">
          {t("settings.developer.recordings.error")}{" "}
          <button type="button" className="underline" onClick={() => void recordings.refetch()}>
            {t("card.retry")}
          </button>
        </p>
      )}
      {recordings.data?.length === 0 && (
        <p className="text-xs text-muted">{t("settings.developer.recordings.empty")}</p>
      )}
      <ul className="grid gap-3">
        {recordings.data?.map((recording) => (
          <RecordingRow key={recording.file_name} recording={recording} speed={speed} />
        ))}
      </ul>
    </section>
  );
}

function ReplayStatus() {
  const { t } = useTranslation();
  const replay = useReplay();
  const stop = useStopReplay();
  const status = replay.data;
  if (status?.active !== true || status.speed == null || status.file_name == null) return null;
  const progress = status.finished
    ? t("settings.developer.replay.finished")
    : `${formatDuration(status.position_s)} / ${formatDuration(status.duration_s)}`;
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-md border border-accent px-3 py-2 text-sm">
      <span role="status" className="min-w-0">
        <span className="break-all">
          {t("settings.developer.replay.running", { file: status.file_name })}
        </span>{" "}
        <span className="whitespace-nowrap">
          {t("settings.developer.replay.at", {
            speed: t(`settings.developer.replay.speeds.${status.speed}`),
          })}{" "}
          <span className="num text-muted">· {progress}</span>
        </span>
      </span>
      <button
        type="button"
        className={`${button} ml-auto`}
        disabled={stop.isPending}
        onClick={() => {
          stop.mutate();
        }}
      >
        {t("settings.developer.replay.stop")}
      </button>
    </div>
  );
}

function RecordingRow({ recording, speed }: { recording: Recording; speed: ReplaySpeed }) {
  const { t } = useTranslation();
  const start = useStartReplay();
  const anonymize = useAnonymizeRecording();
  const remove = useDeleteRecording();
  const [confirming, setConfirming] = useState(false);
  const failure = start.error ?? anonymize.error ?? remove.error;
  const meta = [
    new Date(recording.created_at).toLocaleString(),
    formatDuration(recording.duration_s),
    formatSize(recording.size_bytes),
  ].join(" · ");
  return (
    <li className="grid gap-1">
      <div className="flex flex-wrap items-baseline gap-x-2">
        <span className="min-w-0 text-sm font-semibold break-all">{recording.file_name}</span>
        {recording.anonymized && (
          <span className="text-xs text-good">{t("settings.developer.recordings.anonymized")}</span>
        )}
      </div>
      <p className="num text-xs text-muted">{meta}</p>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className={button}
          disabled={start.isPending}
          onClick={() => {
            start.mutate({ file_name: recording.file_name, speed });
          }}
        >
          {t("settings.developer.recordings.replay")}
        </button>
        {!recording.anonymized && (
          <button
            type="button"
            className={button}
            disabled={anonymize.isPending}
            onClick={() => {
              anonymize.mutate(recording.file_name);
            }}
          >
            {t("settings.developer.recordings.anonymize")}
          </button>
        )}
        <button
          type="button"
          className={button}
          disabled={remove.isPending}
          onClick={() => {
            if (confirming) remove.mutate(recording.file_name);
            setConfirming(!confirming);
          }}
        >
          {confirming
            ? t("settings.developer.recordings.confirmDelete")
            : t("settings.developer.recordings.delete")}
        </button>
      </div>
      {failure !== null && (
        <p role="status" className="text-xs text-warn">
          {failure.message}
        </p>
      )}
    </li>
  );
}
