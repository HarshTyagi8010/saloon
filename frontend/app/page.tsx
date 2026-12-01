"use client";

import React, { useEffect, useRef, useState } from "react";
import { CameraModal } from "@/components/CameraModal";
import {
  submitJob,
  getJob,
  getJobResults,
  fetchAuthenticatedImageBlob,
  GenerationResult,
  JobDetails,
} from "@/lib/api";

type GenderType = "women" | "men" | "both";

interface ServiceItem {
  id: string;
  serviceCode: string;
  num: string;
  title: string;
  desc: string;
  genders: GenderType[];
  isAlt?: boolean;
}

const SERVICES_DATA: ServiceItem[] = [
  {
    id: "haircut",
    serviceCode: "hairstyle",
    num: "01",
    title: "Haircut",
    desc: "Layers, fringe, bob, crop, or fade, matched to your face shape.",
    genders: ["women", "men", "both"],
  },
  {
    id: "beard",
    serviceCode: "beard",
    num: "02",
    title: "Beard",
    desc: "Stubble, boxed, full, or goatee, shaped to your jawline.",
    genders: ["men", "both"],
  },
  {
    id: "lipstick",
    serviceCode: "lipstick shade",
    num: "03",
    title: "Lipstick shade",
    desc: "Matte, satin, or gloss in shades that suit your skin tone.",
    genders: ["women", "both"],
  },
  {
    id: "brows",
    serviceCode: "eyebrow shade",
    num: "04",
    title: "Eyebrow shade",
    desc: "Brow colour and shape chosen for your eye and hair colour.",
    genders: ["women", "both"],
  },
  {
    id: "glow",
    serviceCode: "face glow",
    num: "05",
    title: "Skin glow",
    desc: "Glow shades from soft shimmer to bronze, blended to your undertone.",
    genders: ["women", "both"],
    isAlt: true,
  },
  {
    id: "makeup",
    serviceCode: "makeup",
    num: "06",
    title: "Makeup",
    desc: "A polished makeup look selected for the occasion.",
    genders: ["women", "both"],
  },
  {
    id: "clothes",
    serviceCode: "tailored clothes",
    num: "07",
    title: "Tailored clothes",
    desc: "A refined outfit fitted to the person's proportions.",
    genders: ["women", "men", "both"],
  },
];

type PhotoSlotKey = "front" | "side" | "back" | "extra";

interface SlotConfig {
  key: PhotoSlotKey;
  label: string;
  required: boolean;
}

const PHOTO_SLOTS: SlotConfig[] = [
  { key: "front", label: "Front photo", required: true },
  { key: "side", label: "Side profile", required: false },
  { key: "back", label: "Back view", required: false },
  { key: "extra", label: "Extra close-up", required: false },
];

export default function Home() {
  const [selectedTab, setSelectedTab] = useState<number>(0);
  const [genderNotice, setGenderNotice] = useState<string | null>(null);

  const currentGender: GenderType =
    selectedTab === 0 ? "women" : selectedTab === 1 ? "men" : "both";

  const [picks, setPicks] = useState<Record<string, boolean>>({
    haircut: false,
    beard: false,
    glow: false,
    lipstick: false,
    brows: false,
    makeup: false,
    clothes: false,
  });

  const [lipstickShade, setLipstickShade] = useState<string>("Rose");
  const [eyebrowShade, setEyebrowShade] = useState<string>("Taupe");

  // Photo slots state
  const [photos, setPhotos] = useState<Record<PhotoSlotKey, File | null>>({
    front: null,
    side: null,
    back: null,
    extra: null,
  });

  const [photoPreviews, setPhotoPreviews] = useState<Record<PhotoSlotKey, string | null>>({
    front: null,
    side: null,
    back: null,
    extra: null,
  });

  const [cameraSlot, setCameraSlot] = useState<PhotoSlotKey | null>(null);
  const [consent, setConsent] = useState<boolean>(false);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  // Active Job & Results
  const [activeJobId, setActiveJobId] = useState<number | null>(null);
  const [jobDetails, setJobDetails] = useState<JobDetails | null>(null);
  const [results, setResults] = useState<GenerationResult[]>([]);
  const [resultImageUrls, setResultImageUrls] = useState<Record<number, string>>({});

  const fileInputRefs = {
    front: useRef<HTMLInputElement>(null),
    side: useRef<HTMLInputElement>(null),
    back: useRef<HTMLInputElement>(null),
    extra: useRef<HTMLInputElement>(null),
  };

  const handleTabChange = (index: number) => {
    const newGender: GenderType = index === 0 ? "women" : index === 1 ? "men" : "both";
    setSelectedTab(index);

    const removedTitles: string[] = [];
    setPicks((prev) => {
      const updated = { ...prev };
      for (const item of SERVICES_DATA) {
        if (updated[item.id] && !item.genders.includes(newGender)) {
          updated[item.id] = false;
          removedTitles.push(item.title);
        }
      }
      return updated;
    });

    if (removedTitles.length > 0) {
      setGenderNotice(
        `Removed ${removedTitles.join(", ")} because it does not apply to this selection.`
      );
    } else {
      setGenderNotice(null);
    }
  };

  const togglePick = (key: string) => {
    setPicks((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const handleFileSelect = (slot: PhotoSlotKey, file: File | null) => {
    if (!file) return;
    setPhotos((prev) => ({ ...prev, [slot]: file }));
    const url = URL.createObjectURL(file);
    setPhotoPreviews((prev) => ({ ...prev, [slot]: url }));
    setSubmitError(null);
  };

  const removePhoto = (slot: PhotoSlotKey) => {
    setPhotos((prev) => ({ ...prev, [slot]: null }));
    if (photoPreviews[slot]) {
      URL.revokeObjectURL(photoPreviews[slot]!);
    }
    setPhotoPreviews((prev) => ({ ...prev, [slot]: null }));
  };

  const selectedServiceCodes = SERVICES_DATA.filter(
    (item) => item.genders.includes(currentGender) && picks[item.id]
  ).map((item) => item.serviceCode);

  const canSubmit =
    photos.front !== null && selectedServiceCodes.length > 0 && consent;

  const handleSubmit = async () => {
    if (!canSubmit) return;
    setIsSubmitting(true);
    setSubmitError(null);

    try {
      const formData = new FormData();
      formData.append("gender", currentGender);
      formData.append("services", JSON.stringify(selectedServiceCodes));
      formData.append(
        "options",
        JSON.stringify({
          haircut_style: "layers",
          beard_style: "stubble",
          lipstick_shade: lipstickShade,
          eyebrow_shade: eyebrowShade,
          glow_tone: "soft shimmer",
          makeup_look: "polished",
          clothing_style: "smart casual",
        })
      );
      formData.append("consent", "true");

      if (photos.front) formData.append("front", photos.front);
      if (photos.side) formData.append("side", photos.side);
      if (photos.back) formData.append("back", photos.back);
      if (photos.extra) formData.append("extra", photos.extra);

      const job = await submitJob(formData);
      setActiveJobId(job.id);
    } catch (err: any) {
      setSubmitError(err?.message || "Failed to submit try-on request.");
      setIsSubmitting(false);
    }
  };

  // Poll active job status
  useEffect(() => {
    if (!activeJobId) return;

    let isMounted = true;
    const interval = setInterval(async () => {
      try {
        const details = await getJob(activeJobId);
        if (!isMounted) return;
        setJobDetails(details);

        if (details.status === "done" || details.status === "failed") {
          clearInterval(interval);
          setIsSubmitting(false);

          // Fetch final results (images delivered as base64 in JSON)
          const res = await getJobResults(activeJobId);
          if (!isMounted) return;
          setResults(res);
        }
      } catch (err) {
        console.error("Job polling error:", err);
      }
    }, 2000);

    return () => {
      isMounted = false;
      clearInterval(interval);
    };
  }, [activeJobId]);

  const handleDownload = (resItem: GenerationResult) => {
    const url = resItem.image_data;
    if (!url) return;
    const cleanService = resItem.service.toLowerCase().replace(/[^a-z0-9]+/g, "-");
    const link = document.createElement("a");
    link.href = url;
    link.download = `glow-${cleanService}-${activeJobId}.jpg`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  const handleReset = () => {
    setActiveJobId(null);
    setJobDetails(null);
    setResults([]);
    setResultImageUrls({});
    setIsSubmitting(false);
    setSubmitError(null);
  };

  const visibleServices = SERVICES_DATA.filter((s) => s.genders.includes(currentGender));

  return (
    <>
      <div className="wrap">
        <nav>
          <div className="logo">
            Glow<span>.</span>
          </div>
          <ul>
            <li>Haircut</li>
            <li>Beard</li>
            <li>Lipstick</li>
            <li>Brows</li>
            <li>Glow</li>
          </ul>
        </nav>

        <header className="hero">
          <div>
            <div className="kicker">Virtual beauty studio</div>
            <h1>
              Try your next look <em>before</em> you book.
            </h1>
            <p className="lede">
              Upload one photo. Choose a haircut, beard, lipstick, brow, or skin glow shade. See
              how it suits your face shape, in seconds.
            </p>
            <a className="cta" href="#try">
              Start your try-on
            </a>
          </div>

          <div className="glass try" id="try">
            <h2>Upload your photo</h2>
            <p className="sub">Works for men and women. Use a clear, front-facing photo.</p>

            {/* Photo Slots Grid */}
            <div className="slots-grid">
              {PHOTO_SLOTS.map((slot) => {
                const hasPhoto = Boolean(photos[slot.key]);
                const previewUrl = photoPreviews[slot.key];

                return (
                  <div
                    key={slot.key}
                    className={`slot-box ${hasPhoto ? "has-photo" : ""}`}
                  >
                    <div>
                      <div className="slot-header">
                        {slot.label}{" "}
                        <span>{slot.required ? "(Required)" : "(Optional)"}</span>
                      </div>

                      {hasPhoto && previewUrl ? (
                        <div className="w-14 h-14 mx-auto mb-1 border border-ink/20 overflow-hidden bg-white shadow-sm">
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img
                            src={previewUrl}
                            alt={slot.label}
                            className="w-full h-full object-cover"
                          />
                        </div>
                      ) : null}
                    </div>

                    <div>
                      {hasPhoto ? (
                        <button
                          type="button"
                          className="btn-remove"
                          onClick={() => removePhoto(slot.key)}
                        >
                          Remove
                        </button>
                      ) : (
                        <div className="slot-btns">
                          <button
                            type="button"
                            className="btn-slot"
                            onClick={() => fileInputRefs[slot.key].current?.click()}
                          >
                            From gallery
                          </button>
                          <button
                            type="button"
                            className="btn-slot"
                            onClick={() => setCameraSlot(slot.key)}
                          >
                            Open camera
                          </button>
                        </div>
                      )}

                      <input
                        ref={fileInputRefs[slot.key]}
                        type="file"
                        accept="image/jpeg,image/png,image/webp"
                        className="hidden"
                        onChange={(e) => {
                          const file = e.target.files?.[0] || null;
                          handleFileSelect(slot.key, file);
                          e.target.value = "";
                        }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Consent Checkbox */}
            <label className="flex items-start gap-2 mt-4 text-xs cursor-pointer text-muted">
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
                className="mt-0.5 accent-rose"
              />
              <span>
                I confirm I have the right to upload these photos and consent to processing for
                try-on preview generation.
              </span>
            </label>

            {submitError && (
              <div className="text-xs text-rose mt-3 font-medium">{submitError}</div>
            )}

            {/* Submit Button */}
            <button
              type="button"
              disabled={!canSubmit || isSubmitting}
              onClick={handleSubmit}
              className="cta w-full text-center mt-4 border-0 cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
            >
              {isSubmitting
                ? "Processing your try-on..."
                : selectedServiceCodes.length === 0
                ? "Select a look below to continue"
                : !photos.front
                ? "Front photo required"
                : !consent
                ? "Consent required"
                : "Generate Try-On"}
            </button>
          </div>
        </header>

        {/* PROGRESS / ACTIVE JOB STATUS */}
        {activeJobId && (
          <section className="glass p-6 my-8">
            <div className="flex justify-between items-center mb-4 flex-wrap gap-2">
              <h3 className="font-serif text-xl font-bold text-ink m-0">
                {jobDetails?.status === "done"
                  ? "Try-On Complete"
                  : jobDetails?.status === "failed"
                  ? "Processing Encountered An Issue"
                  : "Generating Your Preview..."}
              </h3>
              <span className="badge">Job #{activeJobId} · {jobDetails?.status || "queued"}</span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
              {jobDetails?.generations.map((gen) => (
                <div
                  key={gen.id}
                  className="p-3 bg-white/40 border border-ink/10 flex justify-between items-center text-sm"
                >
                  <span className="font-medium capitalize">{gen.service}</span>
                  <span
                    className={`text-xs px-2 py-0.5 font-semibold uppercase ${
                      gen.status === "done"
                        ? "text-emerald-700 bg-emerald-100"
                        : gen.status === "running"
                        ? "text-amber-700 bg-amber-100"
                        : gen.status === "failed"
                        ? "text-rose bg-rose/10"
                        : "text-muted bg-ink/5"
                    }`}
                  >
                    {gen.status}
                  </span>
                </div>
              ))}
            </div>

            {(jobDetails?.status === "done" || jobDetails?.status === "failed") && (
              <div className="mt-4 text-right">
                <button
                  type="button"
                  onClick={handleReset}
                  className="btn-slot font-semibold"
                >
                  Try another look
                </button>
              </div>
            )}
          </section>
        )}

        {/* RESULTS GRID */}
        {results.length > 0 && (
          <section className="results-section">
            <div className="section-head">
              <h2>Your Try-On Results</h2>
              <p>Tailored precisely to your face and chosen style.</p>
            </div>

            <div className="results-grid">
              {results.map((resItem) => {
                const imgDataUrl = resItem.image_data;
                const isFailed = resItem.status === "failed";
                const isQuota =
                  resItem.error_code === "QUOTA_EXCEEDED" ||
                  (resItem.message && resItem.message.toLowerCase().includes("quota"));

                return (
                  <article key={resItem.id} className="glass result-card">
                    <div className="result-img-box">
                      {imgDataUrl ? (
                        /* eslint-disable-next-line @next/next/no-img-element */
                        <img
                          src={imgDataUrl}
                          alt={resItem.service}
                          className="w-full h-full object-cover"
                        />
                      ) : isFailed ? (
                        <div className="text-muted text-xs p-5 text-center leading-relaxed flex items-center justify-center h-full">
                          {isQuota
                            ? "Your daily quota limit has been reached. Please try again later."
                            : "Something went wrong. Please try again."}
                        </div>
                      ) : (
                        <div className="text-muted text-xs italic flex items-center justify-center h-full">Loading image...</div>
                      )}
                    </div>

                    <div className="flex justify-between items-center mb-2">
                      <h4 className="font-serif font-bold text-lg m-0 capitalize text-ink">
                        {resItem.service}
                      </h4>
                    </div>

                    {imgDataUrl && (
                      <div className="flex gap-2 mt-3 pt-3 border-t border-ink/10">
                        <button
                          type="button"
                          className="pick border-0 text-xs py-1.5 px-3"
                          onClick={() => handleDownload(resItem)}
                        >
                          Download
                        </button>
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          </section>
        )}

        {/* SERVICES SECTION */}
        <section>
          <div className="section-head">
            <h2>What do you want to change?</h2>
            <p>Pick one or more. Each look is matched to your face.</p>
          </div>

          {genderNotice && (
            <div className="text-xs text-rose mb-3 italic font-medium">
              {genderNotice}
            </div>
          )}

          <div className="tabs" role="tablist">
            <button
              className="tab"
              role="tab"
              aria-selected={selectedTab === 0}
              onClick={() => handleTabChange(0)}
            >
              For her
            </button>
            <button
              className="tab"
              role="tab"
              aria-selected={selectedTab === 1}
              onClick={() => handleTabChange(1)}
            >
              For him
            </button>
            <button
              className="tab"
              role="tab"
              aria-selected={selectedTab === 2}
              onClick={() => handleTabChange(2)}
            >
              Everyone
            </button>
          </div>

          <div className="grid">
            {visibleServices.map((svc) => {
              const isSelected = Boolean(picks[svc.id]);

              return (
                <article
                  key={svc.id}
                  className={`glass card ${svc.isAlt ? "alt" : ""}`}
                >
                  <span className="num">{svc.num}</span>
                  <h3>{svc.title}</h3>
                  <p>{svc.desc}</p>

                  {/* Swatches for Lipstick */}
                  {svc.id === "lipstick" && (
                    <div className="swatches mb-4" aria-label="Lipstick shades">
                      <button
                        className="sw"
                        style={{ background: "#b5395f" }}
                        aria-pressed={lipstickShade === "Rose"}
                        aria-label="Rose"
                        onClick={() => setLipstickShade("Rose")}
                      />
                      <button
                        className="sw"
                        style={{ background: "#8c2a3e" }}
                        aria-pressed={lipstickShade === "Berry"}
                        aria-label="Berry"
                        onClick={() => setLipstickShade("Berry")}
                      />
                      <button
                        className="sw"
                        style={{ background: "#c46a58" }}
                        aria-pressed={lipstickShade === "Terracotta"}
                        aria-label="Terracotta"
                        onClick={() => setLipstickShade("Terracotta")}
                      />
                      <button
                        className="sw"
                        style={{ background: "#7a3b5c" }}
                        aria-pressed={lipstickShade === "Plum"}
                        aria-label="Plum"
                        onClick={() => setLipstickShade("Plum")}
                      />
                    </div>
                  )}

                  {/* Swatches for Brows */}
                  {svc.id === "brows" && (
                    <div className="swatches mb-4" aria-label="Brow shades">
                      <button
                        className="sw"
                        style={{ background: "#3a2a22" }}
                        aria-pressed={eyebrowShade === "Espresso"}
                        aria-label="Espresso"
                        onClick={() => setEyebrowShade("Espresso")}
                      />
                      <button
                        className="sw"
                        style={{ background: "#6b4a36" }}
                        aria-pressed={eyebrowShade === "Taupe"}
                        aria-label="Taupe"
                        onClick={() => setEyebrowShade("Taupe")}
                      />
                      <button
                        className="sw"
                        style={{ background: "#9a7b62" }}
                        aria-pressed={eyebrowShade === "Soft brown"}
                        aria-label="Soft brown"
                        onClick={() => setEyebrowShade("Soft brown")}
                      />
                    </div>
                  )}

                  <button
                    className="pick"
                    aria-pressed={isSelected}
                    onClick={() => togglePick(svc.id)}
                  >
                    {isSelected ? "Selected" : "Try this"}
                  </button>
                </article>
              );
            })}
          </div>
        </section>
      </div>

      <footer>
        Glow · Prototype UI. Preview results are illustrative until the AI image service is
        connected.
      </footer>

      {/* Camera Capture Modal */}
      {cameraSlot && (
        <CameraModal
          isOpen={true}
          slotName={cameraSlot}
          onClose={() => setCameraSlot(null)}
          onCapture={(file) => {
            handleFileSelect(cameraSlot, file);
            setCameraSlot(null);
          }}
        />
      )}
    </>
  );
}
