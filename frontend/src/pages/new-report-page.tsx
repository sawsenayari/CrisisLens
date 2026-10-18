import { useEffect, useMemo, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { AudioLines, CheckCircle2, FileImage, FileUp, LoaderCircle, Mic, ShieldCheck, Square, Trash2 } from "lucide-react";
import { Link } from "react-router-dom";
import { PageHeader } from "@/components/common/page-header";
import { UrgencyBadge } from "@/components/common/status-badges";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Textarea } from "@/components/ui/textarea";
import { getErrorMessage } from "@/lib/utils";
import { submitReport } from "@/services/api";
import type { ReportResult } from "@/types/api";

const MAX_UPLOAD = 25 * 1024 * 1024;
const scenarios = {
  "U5 · life at risk": "URGENT: water is up to the ceiling, my grandmother cannot move and we are trapped on the first floor, please send a boat",
  "U3 · serious damage": "The bridge on the main road collapsed after the flood, the road is cut but nobody is hurt",
  "U1 · support message": "Thoughts and prayers to everyone affected by the floods",
  "Suspicious · spam": "WIN a free phone!!! click here http://bit.ly/xxx #flood #giveaway",
  "Wildfire · children nearby": "Huge wildfire behind our village, flames are 100 m from the houses, children are still here, smoke everywhere",
  "Duplicate example A": "Street flooded near the school, water 1 meter high, cars floating",
  "Duplicate example B": "Water 1 meter high near the school, cars are floating, street flooded",
};

function FileDrop({ kind, file, onChange, onRemove, error }: {
  kind: "image" | "audio"; file: File | null; onChange: (file: File | null) => void; onRemove: () => void; error: string;
}) {
  const isImage = kind === "image";
  const [isRecording, setIsRecording] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [recordingError, setRecordingError] = useState("");
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const recordingStartedAtRef = useRef(0);
  const discardRecordingRef = useRef(false);
  const accept = isImage ? ".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp" : ".ogg,.oga,.mp3,.wav,.m4a,.webm,.flac,audio/*";

  useEffect(() => () => {
    discardRecordingRef.current = true;
    if (intervalRef.current) clearInterval(intervalRef.current);
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== "inactive") recorder.stop();
    streamRef.current?.getTracks().forEach((track) => track.stop());
  }, []);

  function select(event: ChangeEvent<HTMLInputElement>) {
    const selected = event.target.files?.[0] ?? null;
    onChange(selected);
    event.target.value = "";
  }

  async function startRecording() {
    setRecordingError("");
    if (typeof MediaRecorder === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setRecordingError("Live recording is not supported by this browser. Choose an audio file instead.");
      return;
    }

    let stream: MediaStream | null = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const supportedTypes = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/ogg", "audio/mp4"];
      const mimeType = supportedTypes.find((type) => MediaRecorder.isTypeSupported(type));
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      streamRef.current = stream;
      recorderRef.current = recorder;
      chunksRef.current = [];
      discardRecordingRef.current = false;

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.onerror = () => {
        discardRecordingRef.current = true;
        setRecordingError("Recording failed. Please try again or choose an audio file.");
        setIsRecording(false);
        if (intervalRef.current) clearInterval(intervalRef.current);
        intervalRef.current = null;
        if (recorder.state !== "inactive") recorder.stop();
      };
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
        stream?.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        recorderRef.current = null;
        if (intervalRef.current) clearInterval(intervalRef.current);
        intervalRef.current = null;

        if (discardRecordingRef.current) {
          discardRecordingRef.current = false;
          return;
        }
        setIsRecording(false);
        if (!blob.size) {
          setRecordingError("No audio was captured. Please try recording again.");
          return;
        }

        const mime = blob.type.toLowerCase();
        const extension = mime.includes("ogg") ? "ogg" : mime.includes("mp4") ? "m4a" : mime.includes("wav") ? "wav" : "webm";
        const recordedFile = new File([blob], `recording-${Date.now()}.${extension}`, { type: blob.type || `audio/${extension}` });
        onChange(recordedFile);
      };

      recordingStartedAtRef.current = Date.now();
      setRecordingSeconds(0);
      recorder.start();
      setIsRecording(true);
      intervalRef.current = setInterval(() => {
        setRecordingSeconds(Math.floor((Date.now() - recordingStartedAtRef.current) / 1000));
      }, 1000);
    } catch (cause) {
      stream?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
      recorderRef.current = null;
      setIsRecording(false);
      if (intervalRef.current) clearInterval(intervalRef.current);
      intervalRef.current = null;
      const permissionDenied = cause instanceof DOMException && cause.name === "NotAllowedError";
      setRecordingError(permissionDenied
        ? "Microphone access was denied. Allow microphone access or choose an audio file."
        : "Could not start recording. Check your microphone or choose an audio file.");
    }
  }

  function stopRecording() {
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== "inactive") recorder.stop();
  }

  const formattedRecordingTime = `${Math.floor(recordingSeconds / 60)}:${String(recordingSeconds % 60).padStart(2, "0")}`;

  return (
    <div>
      {file ? <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
        <div className="flex items-center gap-3"><span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-white text-slate-500 shadow-sm">{isImage ? <FileImage className="h-5 w-5" /> : <AudioLines className="h-5 w-5" />}</span><div className="min-w-0 flex-1"><p className="truncate text-sm font-semibold text-slate-800">{file.name}</p><p className="text-xs text-slate-500">{(file.size / 1024 / 1024).toFixed(2)} MB</p></div><Button variant="ghost" size="icon" aria-label={`Remove ${kind}`} onClick={onRemove}><Trash2 className="h-4 w-4 text-slate-500" /></Button></div>
        {isImage && <ImagePreview file={file} />}
        {!isImage && <AudioPreview file={file} />}
      </div> : <label className={`flex min-h-32 flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-50/70 px-4 py-6 text-center transition ${isRecording ? "pointer-events-none opacity-50" : "cursor-pointer hover:border-blue-400 hover:bg-blue-50/40"} focus-within:ring-2 focus-within:ring-blue-600`}>
        <span className="mb-2 flex h-10 w-10 items-center justify-center rounded-xl bg-white text-blue-600 shadow-sm">{isImage ? <FileImage className="h-5 w-5" /> : <AudioLines className="h-5 w-5" />}</span>
        <span className="text-sm font-semibold text-slate-700">Choose {isImage ? "a photo" : "an audio recording"}</span>
        <span className="mt-1 text-xs text-slate-500">{isImage ? "JPG, PNG, WEBP · max 25 MB" : "OGG, MP3, WAV, M4A, WEBM, FLAC · max 25 MB"}</span>
        <input className="sr-only" type="file" accept={accept} onChange={select} disabled={isRecording} />
      </label>}
      {!isImage && !file && <div className="mt-3 flex flex-wrap items-center gap-3">
        {!isRecording ? <Button type="button" variant="outline" onClick={startRecording}>
          <Mic className="h-4 w-4" />Record voice message
        </Button> : <>
          <span className="inline-flex items-center gap-2 text-sm font-medium text-red-700" role="status">
            <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-red-600" />Recording {formattedRecordingTime}
          </span>
          <Button type="button" variant="destructive" onClick={stopRecording}>
            <Square className="h-3.5 w-3.5 fill-current" />Stop recording
          </Button>
        </>}
      </div>}
      {recordingError && <p className="mt-2 text-xs font-medium text-red-700" role="alert">{recordingError}</p>}
      {error && <p className="mt-2 text-xs font-medium text-red-700" role="alert">{error}</p>}
    </div>
  );
}

function ImagePreview({ file }: { file: File }) {
  const url = useMemo(() => URL.createObjectURL(file), [file]);
  useEffect(() => () => URL.revokeObjectURL(url), [url]);
  return <img src={url} alt="Selected evidence preview" className="mt-3 max-h-48 w-full rounded-lg border border-slate-200 bg-white object-contain" />;
}

function AudioPreview({ file }: { file: File }) {
  const url = useMemo(() => URL.createObjectURL(file), [file]);
  useEffect(() => () => URL.revokeObjectURL(url), [url]);
  return <audio className="mt-3 w-full" controls src={url} />;
}

export function NewReportPage() {
  const [text, setText] = useState("");
  const [image, setImage] = useState<File | null>(null);
  const [audio, setAudio] = useState<File | null>(null);
  const [viaN8n, setViaN8n] = useState(true);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState("");
  const [fileError, setFileError] = useState({ image: "", audio: "" });
  const [result, setResult] = useState<ReportResult | null>(null);
  const [template, setTemplate] = useState("");

  function setFile(kind: "image" | "audio", file: File | null) {
    let message = "";
    if (file) {
      if (file.size === 0) message = "This file is empty.";
      else if (file.size > MAX_UPLOAD) message = "File exceeds the 25 MB upload limit.";
      else if (kind === "image" && !["image/jpeg", "image/png", "image/webp"].includes(file.type)) message = "Choose a JPEG, PNG, or WEBP image.";
      else if (kind === "audio" && !/\.(ogg|oga|mp3|wav|m4a|webm|flac)$/i.test(file.name)) message = "Choose a supported audio file.";
    }
    setFileError((current) => ({ ...current, [kind]: message }));
    if (!message) (kind === "image" ? setImage : setAudio)(file);
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(""); setResult(null);
    if (!text.trim() && !image && !audio) { setError("Enter a message or attach a photo/audio file."); return; }
    if (fileError.image || fileError.audio) { setError("Fix the file validation errors before submitting."); return; }
    setBusy(true); setProgress(0);
    try {
      const value = await submitReport({ text, image, audio, viaN8n, onProgress: setProgress });
      setResult(value);
    } catch (err) { setError(getErrorMessage(err)); }
    finally { setBusy(false); }
  }

  function changeTemplate(value: string) {
    setTemplate(value);
    if (value) setText(scenarios[value as keyof typeof scenarios]);
  }

  return (
    <div className="animate-soft-in">
      <PageHeader title="Submit a report" description="Send citizen text, a photo, audio, or a combination. The existing local triage pipeline will analyze and store the report." />
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(300px,0.72fr)]">
        <form onSubmit={onSubmit} className="space-y-5">
          <Card>
            <CardHeader><CardTitle className="text-base">Incident information</CardTitle><p className="text-sm text-slate-500">Share the facts and immediate needs. Do not include unsupported assumptions.</p></CardHeader>
            <CardContent className="space-y-4">
              <label htmlFor="scenario" className="block text-sm font-medium text-slate-700">Optional example template</label>
              <select id="scenario" value={template} onChange={(event) => changeTemplate(event.target.value)} className="h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-700"><option value="">Start with a blank report</option>{Object.keys(scenarios).map((key) => <option key={key} value={key}>{key}</option>)}</select>
              <label htmlFor="report-text" className="block text-sm font-medium text-slate-700">Report message <span className="font-normal text-slate-400">(optional when evidence is attached)</span></label>
              <Textarea id="report-text" value={text} onChange={(event) => setText(event.target.value)} placeholder="Describe what happened, where it happened, and any immediate threat or need…" rows={7} />
              <p className="text-right text-xs text-slate-400">{text.length} characters</p>
              <div className="grid gap-4 md:grid-cols-2">
                <div><label className="mb-2 block text-sm font-medium text-slate-700">Photo evidence</label><FileDrop kind="image" file={image} onChange={(file) => setFile("image", file)} onRemove={() => { setImage(null); setFileError((current) => ({ ...current, image: "" })); }} error={fileError.image} /></div>
                <div><label className="mb-2 block text-sm font-medium text-slate-700">Audio report</label><FileDrop kind="audio" file={audio} onChange={(file) => setFile("audio", file)} onRemove={() => { setAudio(null); setFileError((current) => ({ ...current, audio: "" })); }} error={fileError.audio} /></div>
              </div>
            </CardContent>
          </Card>
          <Card className="border-teal-100">
            <CardContent className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between">
              <label className="flex cursor-pointer items-start gap-3"><input type="checkbox" className="mt-1 h-4 w-4 accent-teal-700" checked={viaN8n} onChange={(event) => setViaN8n(event.target.checked)} /><span><span className="block text-sm font-semibold text-slate-800">Send through n8n alert workflow</span><span className="mt-0.5 block text-xs leading-5 text-slate-500">Disable this to send directly to FastAPI without n8n email routing.</span></span></label>
              <Button type="submit" size="lg" disabled={busy} className="min-w-44">{busy ? <><LoaderCircle className="h-4 w-4 animate-spin" />{progress >= 100 ? "Processing…" : "Uploading…"}</> : <><FileUp className="h-4 w-4" />Submit report</>}</Button>
            </CardContent>
            {busy && <div className="px-5 pb-4"><Progress value={progress} /><p className="mt-2 text-xs text-slate-500">Upload {progress}% · Local analysis may take a few minutes.</p></div>}
          </Card>
        </form>

        <aside className="space-y-4 xl:sticky xl:top-24">
          <Card className="border-blue-100 bg-blue-50/50"><CardContent className="p-5"><div className="flex items-center gap-2 font-semibold text-navy-700"><ShieldCheck className="h-5 w-5 text-blue-700" />What happens next</div><ul className="mt-4 space-y-3 text-sm leading-6 text-slate-600"><li className="flex gap-2"><span className="font-bold text-blue-600">01</span>Audio is transcribed locally; original evidence is retained.</li><li className="flex gap-2"><span className="font-bold text-blue-600">02</span>Local triage models assess risk and identify likely duplicates.</li><li className="flex gap-2"><span className="font-bold text-blue-600">03</span>Retrieved protocol actions are shown only with their source citations.</li><li className="flex gap-2"><span className="font-bold text-blue-600">04</span>High-urgency or uncertain cases can be sent for human review.</li></ul><p className="mt-4 border-t border-blue-100 pt-3 text-xs leading-5 text-slate-500">Images are classified by the local image model. `llama3.2:latest` is text-only.</p></CardContent></Card>
          {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</div>}
          {result && <Card className="border-emerald-200"><CardHeader><CardTitle className="flex items-center gap-2 text-base text-emerald-800"><CheckCircle2 className="h-5 w-5" />Report received</CardTitle><p className="text-sm text-slate-500">Report #{result.id} · {result.latency_s.toFixed(1)} seconds</p></CardHeader><CardContent className="space-y-3"><div className="flex flex-wrap gap-2"><UrgencyBadge urgency={result.dispatch.urgency ?? 1} /><span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700">{result.dispatch.team ?? "unassigned"}</span></div><p className="text-sm leading-6 text-slate-700">{result.intake.summary_fr}</p>{result.duplicate && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">Duplicate detected; automatic alerting is suppressed.</p>}{audio && <p className="text-xs text-slate-600">Transcription: {result.transcription_status}{result.transcription_error ? ` · ${result.transcription_error}` : ""}</p>}<Button asChild variant="outline" className="w-full"><Link to={`/incidents/${result.id}`}>Open incident details</Link></Button></CardContent></Card>}
        </aside>
      </div>
    </div>
  );
}
