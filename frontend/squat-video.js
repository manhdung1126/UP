const visionRoot = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.22-rc.20250304";
const modelUrl = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task";
const maxDurationSeconds = 60;
const maxBytes = 150_000_000;

// Landmark indices per side: [shoulder, elbow, wrist, hip, knee, ankle, foot_index]
const SIDES = [
  { name: "left", idx: [11, 13, 15, 23, 25, 27, 31] },
  { name: "right", idx: [12, 14, 16, 24, 26, 28, 32] },
];

const SKELETON_EDGES = [
  [0, 1], // shoulder - elbow
  [1, 2], // elbow - wrist
  [0, 3], // shoulder - hip
  [3, 4], // hip - knee
  [4, 5], // knee - ankle
  [5, 6], // ankle - foot_index
];

export const EXERCISES = [
  {
    id: "triceps",
    label: "Triceps Pushdown / Extension",
    match: /triceps?|pushdown|kickback|skull\s?crusher|overhead.*ext|tay sau/i,
    cameraHint: "Quay ngang (side view), thấy rõ vai, khuỷu tay, cổ tay và hông. Giữ khuỷu tay ép sát thân.",
    jointIndices: [0, 1, 2], // shoulder - elbow - wrist
    jointLabel: "Góc khuỷu 2D",
    direction: "extend",
    startAngle: 98,
    peakAngle: 148,
    goodPeakAngle: 162,
    phaseLabels: { waiting: "Vào khung hình", ready: "Tay gập sẵn sàng", active: "Đang duỗi tay xuống", peak: "Khóa tay sau" },
    goodLabel: "Duỗi hết biên độ",
    shallowLabel: "Duỗi thẳng tay thêm",
    formCheck(points, w, h, side, angle) {
      if (angle == null || angle < 110) return null;
      const swing = tripletAngle(points, w, h, [side[1], side[0], side[3]], 0.55);
      if (swing != null && swing > 36) return "Giữ cố định khuỷu tay ép sát sườn, tránh đẩy bằng vai";
      return null;
    },
  },
  {
    id: "pull",
    label: "Lat Pulldown / Pull-up / Row",
    match: /pulldown|pull[- ]?ups?|chin[- ]?ups?|cable rows?|barbell row|dumbbell row|face pull|seated.*row|bent over.*row|kéo xô|kéo lưng|xà đơn/i,
    cameraHint: "Quay ngang hoặc chéo 45°, thấy rõ vai, khuỷu tay và cổ tay xuyên suốt biên độ kéo.",
    jointIndices: [0, 1, 2], // shoulder - elbow - wrist
    jointLabel: "Góc khuỷu 2D",
    direction: "flex",
    startAngle: 145,
    peakAngle: 90,
    goodPeakAngle: 74,
    phaseLabels: { waiting: "Vào khung hình", ready: "Tay duỗi thẳng", active: "Đang kéo", peak: "Đỉnh co lưng" },
    goodLabel: "Kéo đủ biên độ",
    shallowLabel: "Kéo sâu thêm chút",
    formCheck(points, w, h, side, angle) {
      if (angle == null || angle > 125) return null;
      const torso = tripletAngle(points, w, h, [side[0], side[3], side[4]], 0.5);
      if (torso != null && torso < 65) return "Giữ lưng thẳng, tránh gù khi kéo";
      return null;
    },
  },
  {
    id: "leg_curl",
    label: "Leg Curl (Đùi sau)",
    match: /leg curls?|hamstring curl|cuốn đùi/i,
    cameraHint: "Quay ngang (side view) máy tập, thấy rõ hông, đầu gối và cổ chân.",
    jointIndices: [3, 4, 5], // hip - knee - ankle
    jointLabel: "Góc gối 2D",
    direction: "flex",
    startAngle: 148,
    peakAngle: 95,
    goodPeakAngle: 75,
    phaseLabels: { waiting: "Vào khung hình", ready: "Chân duỗi", active: "Đang cuốn gót", peak: "Đỉnh co đùi sau" },
    goodLabel: "Co hết biên độ",
    shallowLabel: "Cuốn gót cao thêm chút",
    formCheck(points, w, h, side, angle) {
      if (angle == null || angle > 125) return null;
      const hip = tripletAngle(points, w, h, [side[0], side[3], side[4]], 0.5);
      if (hip != null && hip < 140) return "Ép sát hông xuống đệm ghế khi cuốn";
      return null;
    },
  },
  {
    id: "squat",
    label: "Squat / Lunge / Leg Press",
    match: /squat|lunge|leg press|chùng chân|đạp đùi/i,
    cameraHint: "Quay ngang (side view), thấy trọn vai, hông, gối và cổ chân.",
    jointIndices: [3, 4, 5], // hip - knee - ankle
    jointLabel: "Góc gối 2D",
    direction: "flex",
    startAngle: 150,
    peakAngle: 115,
    goodPeakAngle: 95,
    phaseLabels: { waiting: "Vào khung hình", ready: "Chân duỗi", active: "Đang hạ xuống", peak: "Đáy động tác" },
    goodLabel: "Đạt độ sâu",
    shallowLabel: "Chưa đủ sâu",
    formCheck(points, w, h, side, angle) {
      if (angle == null || angle > 125) return null;
      const shoulder = points[side[0]];
      const hip = points[side[3]];
      if (!isVisible(shoulder) || !isVisible(hip)) return null;
      const dx = Math.abs((shoulder.x - hip.x) * w);
      const dy = Math.abs((hip.y - shoulder.y) * h);
      const leanDeg = (Math.atan2(dx, Math.max(1, dy)) * 180) / Math.PI;
      if (leanDeg > 52) return "Gập lưng hơi nhiều — giữ ngực mở";
      return null;
    },
  },
  {
    id: "pushup",
    label: "Bench Press / Push-up",
    match: /push[- ]?ups?|hít đất|chống đẩy|bench press|chest press|dip/i,
    cameraHint: "Quay ngang thân người, thấy rõ vai, khuỷu tay, cổ tay (và hông với hít đất).",
    jointIndices: [0, 1, 2], // shoulder - elbow - wrist
    jointLabel: "Góc khuỷu 2D",
    direction: "flex",
    startAngle: 148,
    peakAngle: 105,
    goodPeakAngle: 92,
    phaseLabels: { waiting: "Vào khung hình", ready: "Tay duỗi", active: "Đang hạ", peak: "Điểm thấp nhất" },
    goodLabel: "Đạt biên độ",
    shallowLabel: "Hạ sâu thêm chút",
    formCheck(points, w, h, side, angle) {
      if (angle == null || angle > 135) return null;
      const bodyAngle = tripletAngle(points, w, h, [side[0], side[3], side[5]], 0.5);
      if (bodyAngle != null && bodyAngle < 148) return "Giữ lưng–hông thẳng hàng";
      return null;
    },
  },
  {
    id: "curl",
    label: "Bicep / Hammer Curl",
    match: /bicep|hammer|barbell curl|dumbbell curl|preacher curl|cable curl|curl|cuốn tạ/i,
    cameraHint: "Quay ngang hoặc chéo 45°, thấy rõ vai, khuỷu tay, cổ tay và hông.",
    jointIndices: [0, 1, 2], // shoulder - elbow - wrist
    jointLabel: "Góc khuỷu 2D",
    direction: "flex",
    startAngle: 140,
    peakAngle: 68,
    goodPeakAngle: 55,
    phaseLabels: { waiting: "Vào khung hình", ready: "Duỗi tay", active: "Đang cuốn lên", peak: "Đỉnh co cơ" },
    goodLabel: "Co hết biên độ",
    shallowLabel: "Cuốn cao thêm chút",
    formCheck(points, w, h, side, angle) {
      if (angle == null || angle > 120) return null;
      const swing = tripletAngle(points, w, h, [side[1], side[0], side[3]], 0.55);
      if (swing != null && swing > 38) return "Giữ cố định khuỷu tay, tránh đánh lưng";
      return null;
    },
  },
  {
    id: "press",
    label: "Shoulder / Overhead Press",
    match: /shoulder press|overhead press|military press|arnold press|đẩy vai/i,
    cameraHint: "Quay chính diện hoặc chéo 45°, thấy rõ vai, khuỷu tay và cổ tay.",
    jointIndices: [0, 1, 2], // shoulder - elbow - wrist
    jointLabel: "Góc khuỷu 2D",
    direction: "extend",
    startAngle: 105,
    peakAngle: 150,
    goodPeakAngle: 162,
    phaseLabels: { waiting: "Vào khung hình", ready: "Vị trí chuẩn bị", active: "Đang đẩy lên", peak: "Khóa đỉnh" },
    goodLabel: "Duỗi hết biên độ",
    shallowLabel: "Đẩy thẳng tay thêm",
    formCheck(points, w, h, side, angle) {
      if (angle == null || angle < 145) return null;
      const shoulder = points[side[0]];
      const wrist = points[side[2]];
      if (isVisible(shoulder) && isVisible(wrist) && wrist.y > shoulder.y) {
        return "Đẩy tạ thẳng lên qua đầu";
      }
      return null;
    },
  },
  {
    id: "lateral",
    label: "Side Lateral Raise",
    match: /lateral raise|front raise|dang vai|nâng vai/i,
    cameraHint: "Quay chính diện, thấy trọn hai vai, hông và cánh tay.",
    jointIndices: [3, 0, 2], // hip - shoulder - wrist
    jointLabel: "Góc dang vai 2D",
    direction: "extend",
    startAngle: 34,
    peakAngle: 72,
    goodPeakAngle: 82,
    phaseLabels: { waiting: "Vào khung hình", ready: "Tay xuôi thân", active: "Đang nâng tay", peak: "Ngang vai" },
    goodLabel: "Đạt ngang vai",
    shallowLabel: "Nâng ngang vai thêm",
    formCheck(points, w, h, side, angle) {
      if (angle == null || angle < 55) return null;
      const elbow = tripletAngle(points, w, h, [side[0], side[1], side[2]], 0.5);
      if (elbow != null && elbow < 125) return "Duỗi nhẹ khuỷu tay khi nâng";
      return null;
    },
  },
  {
    id: "hinge",
    label: "Romanian Deadlift (Gập hông)",
    match: /deadlift|rdl|good morning|hip thrust|gập hông/i,
    cameraHint: "Quay ngang (side view), thấy trọn vai, hông, gối và cổ chân.",
    jointIndices: [0, 3, 4], // shoulder - hip - knee
    jointLabel: "Góc hông 2D",
    direction: "flex",
    startAngle: 155,
    peakAngle: 118,
    goodPeakAngle: 100,
    phaseLabels: { waiting: "Vào khung hình", ready: "Đứng thẳng", active: "Đang gập hông", peak: "Đáy gập hông" },
    goodLabel: "Đạt biên độ hông",
    shallowLabel: "Gập hông sâu thêm",
    formCheck(points, w, h, side, angle) {
      if (angle == null || angle > 130) return null;
      const knee = tripletAngle(points, w, h, [side[3], side[4], side[5]], 0.55);
      if (knee != null && knee < 130) return "Giữ gối hơi mềm, đẩy hông ra sau";
      return null;
    },
  },
  {
    id: "core",
    label: "Crunches / Leg Raise (Bụng)",
    match: /crunch|sit[- ]?up|leg raise|knee raise|gập bụng/i,
    cameraHint: "Quay ngang (side view), thấy trọn vai, hông và đầu gối.",
    jointIndices: [0, 3, 4], // shoulder - hip - knee
    jointLabel: "Góc gập bụng 2D",
    direction: "flex",
    startAngle: 138,
    peakAngle: 98,
    goodPeakAngle: 82,
    phaseLabels: { waiting: "Vào khung hình", ready: "Tư thế duỗi", active: "Đang siết bụng", peak: "Đỉnh co cơ bụng" },
    goodLabel: "Siết đủ biên độ",
    shallowLabel: "Gập siết thêm chút",
    formCheck() {
      return null;
    },
  },
  {
    id: "calf",
    label: "Calf Raise (Nhón bắp chân)",
    match: /calf raises?|nhón bắp chân/i,
    cameraHint: "Quay ngang tầm thấp (side view), thấy rõ đầu gối, cổ chân và mũi bàn chân.",
    jointIndices: [4, 5, 6], // knee - ankle - foot_index
    jointLabel: "Góc cổ chân 2D",
    direction: "extend",
    startAngle: 98,
    peakAngle: 118,
    goodPeakAngle: 126,
    phaseLabels: { waiting: "Vào khung hình", ready: "Gót chân hạ", active: "Đang nhón gót", peak: "Đỉnh nhón chân" },
    goodLabel: "Nhón hết biên độ",
    shallowLabel: "Nhón cao gót thêm",
    formCheck(points, w, h, side, angle) {
      if (angle == null || angle < 110) return null;
      const knee = tripletAngle(points, w, h, [side[3], side[4], side[5]], 0.5);
      if (knee != null && knee < 155) return "Giữ thẳng gối để dồn lực vào bắp chân";
      return null;
    },
  },
];

export function matchExerciseProfile(exerciseName) {
  const name = String(exerciseName || "").trim();
  if (name) {
    const found = EXERCISES.find((item) => item.match.test(name));
    if (found) return { profile: found, matched: true };
  }
  return { profile: EXERCISES[0], matched: false };
}

export function getExerciseProfile(id) {
  return EXERCISES.find((item) => item.id === id) || EXERCISES[0];
}

function isVisible(point, minVis = 0.55) {
  return Boolean(
    point &&
      (point.visibility ?? 1) >= minVis &&
      point.x >= 0 &&
      point.x <= 1 &&
      point.y >= 0 &&
      point.y <= 1,
  );
}

export function tripletAngle(points, width, height, [a, b, c], minVis = 0.55) {
  const pa = points?.[a];
  const pb = points?.[b];
  const pc = points?.[c];
  if (!isVisible(pa, minVis) || !isVisible(pb, minVis) || !isVisible(pc, minVis)) {
    return null;
  }
  const ax = (pa.x - pb.x) * width;
  const ay = (pa.y - pb.y) * height;
  const bx = (pc.x - pb.x) * width;
  const by = (pc.y - pb.y) * height;
  const length = Math.hypot(ax, ay) * Math.hypot(bx, by);
  if (!length) return null;
  const cosine = (ax * bx + ay * by) / length;
  return (Math.acos(Math.max(-1, Math.min(1, cosine))) * 180) / Math.PI;
}

function sideVisibility(points, side, jointIndices) {
  let sum = 0;
  for (const j of jointIndices) {
    const p = points?.[side[j]];
    if (!isVisible(p, 0.5)) return -1;
    sum += p.visibility ?? 0.8;
  }
  return sum / jointIndices.length;
}

export function measureProfileFrame(points, width, height, profile, preferredSideIdx = null) {
  if (!points?.length) return { angle: null, sideIdx: preferredSideIdx ?? 0, cue: null };
  const scores = SIDES.map((s) => sideVisibility(points, s.idx, profile.jointIndices));
  let chosen = 0;
  if (preferredSideIdx != null && scores[preferredSideIdx] > 0) {
    const other = preferredSideIdx === 0 ? 1 : 0;
    // Hysteresis prevents skeleton flickering between sides when angled slightly.
    chosen = scores[other] > scores[preferredSideIdx] + 0.12 ? other : preferredSideIdx;
  } else {
    chosen = scores[1] > scores[0] ? 1 : 0;
  }
  const side = SIDES[chosen].idx;
  const jointLandmarks = profile.jointIndices.map((j) => side[j]);
  const angle = tripletAngle(points, width, height, jointLandmarks, 0.55);
  const cue = angle != null ? profile.formCheck(points, width, height, side, angle) : null;
  return { angle, sideIdx: chosen, side, cue };
}

export function createRepTracker(profile) {
  let phase = "waiting"; // waiting | ready | peak
  let streak = 0;
  let gap = 0;
  let currentExtreme = null;
  let currentExtremeTime = 0;
  let currentCue = null;
  const reps = [];
  const isFlex = profile.direction === "flex";

  const atStart = (angle) =>
    isFlex ? angle >= profile.startAngle : angle <= profile.startAngle;
  const atPeak = (angle) =>
    isFlex ? angle <= profile.peakAngle : angle >= profile.peakAngle;
  const isGoodPeak = (angle) =>
    isFlex ? angle <= profile.goodPeakAngle : angle >= profile.goodPeakAngle;
  const isMoreExtreme = (angle, prev) =>
    prev == null || (isFlex ? angle < prev : angle > prev);

  function push({ time = 0, angle, cue = null }) {
    if (angle == null) {
      streak = 0;
      if (++gap >= 4) {
        phase = "waiting";
        currentExtreme = null;
        currentCue = null;
      }
      return { completedRep: null, phase, count: reps.length, cue: null };
    }
    gap = 0;

    let completedRep = null;
    if (phase === "waiting") {
      if (atStart(angle)) {
        if (++streak >= 2) {
          phase = "ready";
          streak = 0;
        }
      } else {
        streak = 0;
      }
    } else if (phase === "ready") {
      if (cue) currentCue = cue;
      if (atPeak(angle)) {
        if (isMoreExtreme(angle, currentExtreme)) {
          currentExtreme = angle;
          currentExtremeTime = time;
        }
        if (++streak >= 2) {
          phase = "peak";
          streak = 0;
        }
      } else {
        streak = 0;
        if (atStart(angle)) {
          currentExtreme = null;
          currentCue = null;
        }
      }
    } else if (phase === "peak") {
      if (cue) currentCue = cue;
      if (isMoreExtreme(angle, currentExtreme)) {
        currentExtreme = angle;
        currentExtremeTime = time;
      }
      if (atStart(angle)) {
        if (++streak >= 2) {
          completedRep = {
            index: reps.length + 1,
            peakAngle: Math.round(currentExtreme ?? angle),
            peakTime: currentExtremeTime || time,
            good: isGoodPeak(currentExtreme ?? angle),
            cue: currentCue,
          };
          reps.push(completedRep);
          phase = "ready";
          streak = 0;
          currentExtreme = null;
          currentCue = null;
        }
      } else {
        streak = 0;
      }
    }

    const displayPhase =
      phase === "waiting"
        ? "waiting"
        : phase === "peak"
          ? "peak"
          : !atStart(angle)
            ? "active"
            : "ready";
    return { completedRep, phase: displayPhase, count: reps.length, cue };
  }

  function summary() {
    const count = reps.length;
    const goodCount = reps.filter((r) => r.good).length;
    const bestPeak = count
      ? reps.reduce(
          (best, r) =>
            best == null || (isFlex ? r.peakAngle < best : r.peakAngle > best)
              ? r.peakAngle
              : best,
          null,
        )
      : null;
    const cueCounts = new Map();
    for (const r of reps) {
      if (r.cue) cueCounts.set(r.cue, (cueCounts.get(r.cue) || 0) + 1);
    }
    let topCue = null;
    let topFreq = 0;
    for (const [text, freq] of cueCounts) {
      if (freq > topFreq) {
        topFreq = freq;
        topCue = text;
      }
    }
    return { count, goodCount, bestPeak, reps: [...reps], topCue };
  }

  return { push, summary };
}

let visionFilesPromise;
let modelBufferPromise;

function loadVision() {
  visionFilesPromise ??= import(visionRoot + "/vision_bundle.mjs")
    .then(async ({ FilesetResolver, PoseLandmarker }) => ({
      files: await FilesetResolver.forVisionTasks(visionRoot + "/wasm"),
      PoseLandmarker,
    }))
    .catch((error) => {
      visionFilesPromise = null;
      throw error;
    });
  return visionFilesPromise;
}

function loadModelBuffer(signal) {
  modelBufferPromise ??= fetch(modelUrl, { signal, credentials: "omit" })
    .then(async (response) => {
      if (!response.ok) throw new Error("Không tải được mô hình AI.");
      return new Uint8Array(await response.arrayBuffer());
    })
    .catch((error) => {
      modelBufferPromise = null;
      throw error;
    });
  return modelBufferPromise;
}

async function createPoseDetector(signal) {
  const [{ files, PoseLandmarker }, modelAssetBuffer] = await Promise.all([
    loadVision(),
    loadModelBuffer(signal),
  ]);
  signal.throwIfAborted();
  // Clone the cached buffer so MediaPipe WASM transfer never detaches our shared cache.
  const bufferCopy = () => new Uint8Array(modelAssetBuffer);
  for (const delegate of ["GPU", "CPU"]) {
    try {
      const detector = await PoseLandmarker.createFromOptions(files, {
        baseOptions: { modelAssetBuffer: bufferCopy(), delegate },
        runningMode: "VIDEO",
        minPoseDetectionConfidence: 0.55,
        minTrackingConfidence: 0.55,
      });
      signal.throwIfAborted();
      return { detector, delegate };
    } catch (error) {
      if (signal.aborted || delegate === "CPU") throw error;
    }
  }
  throw new Error("Không khởi tạo được mô hình phân tích.");
}

function waitForVideo(video, event, signal, start) {
  signal.throwIfAborted();
  return new Promise((resolve, reject) => {
    const listeners = new AbortController();
    const finish = (error) => {
      listeners.abort();
      clearTimeout(timeout);
      if (error) reject(error);
      else resolve();
    };
    const options = { signal: listeners.signal, once: true };
    const fail = () =>
      finish(new Error("Không đọc được video này. Hãy thử tệp MP4 hoặc WebM khác."));
    const timeout = setTimeout(fail, 10000);
    signal.addEventListener("abort", () => finish(signal.reason), options);
    video.addEventListener("error", fail, options);
    video.addEventListener(event, () => finish(), options);
    try {
      start();
    } catch (error) {
      finish(error);
    }
  });
}

function drawSkeletonOverlay(ctx, width, height, points, side, profile, angle, phase, cue, mirrored) {
  ctx.clearRect(0, 0, width, height);
  if (!points?.length || !side) return;

  const isPeak = phase === "peak";
  const isGood =
    angle != null &&
    (profile.direction === "flex"
      ? angle <= profile.goodPeakAngle
      : angle >= profile.goodPeakAngle);
  const strokeColor = cue
    ? "#f59e0b"
    : isPeak || isGood
      ? "#22c55e"
      : phase === "active"
        ? "#f97316"
        : "#38bdf8";

  const lw = Math.max(3, width / 140);
  ctx.lineWidth = lw;
  ctx.lineCap = "round";
  ctx.strokeStyle = strokeColor;

  for (const [ia, ib] of SKELETON_EDGES) {
    const from = points[side[ia]];
    const to = points[side[ib]];
    if (!isVisible(from, 0.5) || !isVisible(to, 0.5)) continue;
    ctx.beginPath();
    ctx.moveTo(from.x * width, from.y * height);
    ctx.lineTo(to.x * width, to.y * height);
    ctx.stroke();
  }

  // Highlight active joint vertex + dots
  const vertexIdx = side[profile.jointIndices[1]];
  for (const lmIdx of side) {
    const pt = points[lmIdx];
    if (!isVisible(pt, 0.5)) continue;
    ctx.beginPath();
    ctx.fillStyle = lmIdx === vertexIdx ? "#ffffff" : strokeColor;
    ctx.arc(pt.x * width, pt.y * height, lmIdx === vertexIdx ? lw * 1.6 : lw * 1.05, 0, Math.PI * 2);
    ctx.fill();
  }

  // Draw crisp angle callout right beside the active joint (un-mirrored if selfie view)
  const vertex = points[vertexIdx];
  if (angle != null && isVisible(vertex, 0.5)) {
    const x = vertex.x * width;
    const y = vertex.y * height;
    const text = `${Math.round(angle)}°`;
    const fontSize = Math.max(14, Math.round(width / 28));
    ctx.save();
    ctx.translate(x, y - fontSize * 0.9);
    if (mirrored) ctx.scale(-1, 1);
    ctx.font = `700 ${fontSize}px ui-monospace, SFMono-Regular, Menlo, monospace`;
    const padX = 7;
    const metrics = ctx.measureText(text);
    const boxW = metrics.width + padX * 2;
    const boxH = fontSize + 8;
    ctx.fillStyle = "rgba(15, 17, 21, 0.85)";
    ctx.beginPath();
    ctx.roundRect(-boxW / 2, -boxH / 2, boxW, boxH, 6);
    ctx.fill();
    ctx.strokeStyle = strokeColor;
    ctx.lineWidth = 1.5;
    ctx.stroke();
    ctx.fillStyle = "#f3f4f6";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, 0, 1);
    ctx.restore();
  }
}

async function scanRecordedVideo(video, profile, signal, progress, status) {
  let detector;
  try {
    const created = await createPoseDetector(signal);
    detector = created.detector;
    status.textContent = "Đang phân tích từng khung hình…";
    progress.value = 0;

    const { videoWidth, videoHeight, duration } = video;
    const step = duration > 25 ? 0.15 : 0.125;
    const frames = [];
    const totalSteps = Math.max(1, Math.ceil((duration - 0.05) / step));
    let stepNum = 0;
    let lastTs = 0;

    for (let time = 0.05; time < duration; time += step) {
      await waitForVideo(video, "seeked", signal, () => {
        video.currentTime = time;
      });
      signal.throwIfAborted();
      const ts = Math.max(lastTs + 1, Math.round(time * 1000));
      lastTs = ts;
      const { landmarks } = detector.detectForVideo(video, ts);
      const points = landmarks[0] ?? [];
      const sideAngles = SIDES.map((s) =>
        tripletAngle(
          points,
          videoWidth,
          videoHeight,
          profile.jointIndices.map((j) => s.idx[j]),
          0.55,
        ),
      );
      frames.push({ time, points, sideAngles });
      stepNum++;
      const pct = Math.min(99, Math.floor((stepNum / totalSteps) * 100));
      progress.value = pct;
      status.textContent = `Đang phân tích… ${pct}% (${Math.min(Math.ceil(duration), Math.floor(time))}/${Math.ceil(duration)}s)`;
    }

    const coverage = SIDES.map(
      (_, idx) => frames.filter((f) => f.sideAngles[idx] != null).length,
    );
    const sideIdx = coverage[1] > coverage[0] ? 1 : 0;
    const side = SIDES[sideIdx].idx;
    const tracker = createRepTracker(profile);
    const analyzedFrames = frames.map(({ time, points, sideAngles }) => {
      const angle = sideAngles[sideIdx];
      const cue =
        angle != null ? profile.formCheck(points, videoWidth, videoHeight, side, angle) : null;
      const tick = tracker.push({ time, angle, cue });
      return { time, points, angle, phase: tick.phase, cue };
    });

    return {
      side,
      step,
      coverage: coverage[sideIdx],
      frames: analyzedFrames,
      summary: tracker.summary(),
    };
  } finally {
    detector?.close();
  }
}

export function openSquatVideo(signal, close, applyReps, { exerciseName = "", allowApply = true, premium = true, onPremium = () => {} } = {}) {
  const get = (id) => document.getElementById(id);
  const dialog = get("squat-video");
  const titleEl = get("squat-video-title");
  const profileSelect = get("pose-exercise-profile");
  const hintEl = get("pose-camera-hint");
  const tabLive = get("pose-tab-live");
  const tabUpload = get("pose-tab-upload");
  const livePanel = get("pose-live-panel");
  const uploadPanel = get("pose-upload-panel");

  // Live camera elements
  const camVideo = get("pose-live-video");
  const camCanvas = get("pose-live-canvas");
  const camCtx = camCanvas.getContext("2d");
  const camToggle = get("pose-cam-toggle");
  const camFlip = get("pose-cam-flip");
  const camReset = get("pose-cam-reset");
  const camStage = get("pose-live-stage");
  const hudReps = get("pose-hud-reps");
  const hudPhase = get("pose-hud-phase");
  const hudAngle = get("pose-hud-angle");
  const hudCue = get("pose-hud-cue");

  // Upload video elements
  const fileInput = get("squat-file");
  const video = get("squat-playback");
  const canvas = get("squat-overlay");
  const context = canvas.getContext("2d");
  const preview = get("squat-preview");
  const status = get("squat-message");
  const angleLabel = get("squat-angle");
  const progress = get("squat-progress");
  const summaryBox = get("pose-video-summary");
  const repChips = get("pose-rep-chips");
  const use = get("squat-use");
  const cancel = get("squat-cancel");

  const options = { signal };
  let mode = "live"; // "live" | "upload"
  let requestedExerciseName = String(exerciseName || "").trim();
  const initialMatch = matchExerciseProfile(requestedExerciseName);
  let currentProfile = initialMatch.profile;
  let initialMatched = initialMatch.matched;
  const freeProfiles = new Set(["squat", "pushup", "curl"]);
  if (!premium && !freeProfiles.has(currentProfile.id)) {
    if (requestedExerciseName && initialMatched) { onPremium("camera"); return; }
    currentProfile = getExerciseProfile("squat");
  }

  // Live camera state
  let camRunning = false;
  let camFacing = "user";
  let camStream = null;
  let camDetector = null;
  let camAbort = null;
  let camRaf = null;
  let camTracker = createRepTracker(currentProfile);
  let camLastVideoTime = -1;
  let camLastTs = 0;
  let camSideIdx = null;

  // Upload video state
  let analysis = null;
  let url = null;
  let result = null;
  let count = 0;
  let playbackFrame = null;

  // Populate profile dropdown once per open
  profileSelect.replaceChildren(
    ...EXERCISES.map((ex) => {
      const opt = document.createElement("option");
      opt.value = ex.id;
      opt.textContent = ex.label + (!premium && !freeProfiles.has(ex.id) ? " · Premium" : "");
      return opt;
    }),
  );
  profileSelect.value = currentProfile.id;

  function syncProfileCopy() {
    titleEl.textContent = requestedExerciseName
      ? `Camera AI · ${requestedExerciseName}`
      : `Camera AI · ${currentProfile.label}`;
    if (requestedExerciseName && !initialMatched) {
      hintEl.textContent = `Chưa có mẫu đo riêng cho “${requestedExerciseName}” — hãy chọn nhóm động tác phù hợp ở trên. ${currentProfile.cameraHint}`;
    } else if (requestedExerciseName) {
      hintEl.textContent = `Đã đồng bộ kiểu đo: ${currentProfile.label} · ${currentProfile.cameraHint}`;
    } else {
      hintEl.textContent = currentProfile.cameraHint;
    }
    if (!result) angleLabel.textContent = `${currentProfile.jointLabel} · —`;
    if (!camRunning) {
      hudAngle.textContent = "—";
      hudPhase.textContent = currentProfile.phaseLabels.waiting;
      hudCue.textContent = "Bấm “Bật camera” để đếm rep và kiểm tra tư thế trực tiếp.";
    }
  }

  function syncApplyButton(repsCount) {
    count = repsCount;
    if (!allowApply || repsCount <= 0) {
      use.hidden = true;
      return;
    }
    use.hidden = false;
    use.textContent = `Điền ${repsCount} reps vào hiệp`;
  }

  function stopCamera() {
    camRunning = false;
    camAbort?.abort();
    camAbort = null;
    if (camRaf != null) {
      cancelAnimationFrame(camRaf);
      camRaf = null;
    }
    if (camStream) {
      for (const track of camStream.getTracks()) track.stop();
      camStream = null;
    }
    camVideo.pause();
    camVideo.srcObject = null;
    camDetector?.close();
    camDetector = null;
    camLastVideoTime = -1;
    camSideIdx = null;
    camCtx.clearRect(0, 0, camCanvas.width || 1, camCanvas.height || 1);
    camStage.classList.remove("is-active");
    camStage.style.removeProperty("aspect-ratio");
    camToggle.textContent = "Bật camera trực tiếp";
    camToggle.classList.add("primary");
    camToggle.classList.remove("btn-orange", "danger");
    camToggle.disabled = false;
  }

  function resetLiveTracker() {
    camTracker = createRepTracker(currentProfile);
    hudReps.textContent = "0";
    hudPhase.textContent = currentProfile.phaseLabels.waiting;
    hudAngle.textContent = "—";
    hudCue.textContent = camRunning
      ? "Vào khung hình để bắt đầu đếm rep."
      : "Bấm “Bật camera” để đếm rep và kiểm tra tư thế trực tiếp.";
    hudCue.classList.remove("is-warn", "is-good");
    if (mode === "live") syncApplyButton(0);
  }

  async function startCamera() {
    stopCamera();
    if (!navigator.mediaDevices?.getUserMedia) {
      status.textContent =
        "Trình duyệt không hỗ trợ camera ở địa chỉ này. Hãy mở qua localhost hoặc HTTPS, hoặc chuyển sang tab Video có sẵn.";
      return;
    }
    camAbort = new AbortController();
    const liveSignal = camAbort.signal;
    camToggle.disabled = true;
    camToggle.textContent = "Đang bật camera…";
    status.textContent = "Đang xin quyền camera và tải mô hình AI…";
    let acquiredStream = null;
    try {
      const streamPromise = navigator.mediaDevices
        .getUserMedia({
          video: {
            facingMode: { ideal: camFacing },
            width: { ideal: 640 },
            height: { ideal: 480 },
          },
          audio: false,
        })
        .then((stream) => {
          acquiredStream = stream;
          if (liveSignal.aborted) {
            for (const t of stream.getTracks()) t.stop();
            acquiredStream = null;
          }
          return stream;
        });
      const [stream, created] = await Promise.all([
        streamPromise,
        createPoseDetector(liveSignal),
      ]);
      if (liveSignal.aborted) {
        if (acquiredStream) {
          for (const t of acquiredStream.getTracks()) t.stop();
          acquiredStream = null;
        }
        created.detector.close();
        return;
      }
      camStream = stream;
      acquiredStream = null;
      camDetector = created.detector;
      camVideo.srcObject = stream;
      camVideo.muted = true;
      await camVideo.play();
      if (liveSignal.aborted) {
        stopCamera();
        return;
      }
      const vw = camVideo.videoWidth || 640;
      const vh = camVideo.videoHeight || 480;
      camCanvas.width = vw;
      camCanvas.height = vh;
      camStage.style.aspectRatio = `${vw} / ${vh}`;
      const mirrored = camFacing === "user";
      camStage.classList.toggle("is-mirrored", mirrored);
      camStage.classList.add("is-active");
      camRunning = true;
      camLastVideoTime = -1;
      camLastTs = 0;
      camSideIdx = null;
      resetLiveTracker();
      camToggle.textContent = "Dừng camera";
      camToggle.classList.remove("primary", "btn-orange");
      camToggle.classList.add("danger");
      camToggle.disabled = false;
      status.textContent = `Camera trực tiếp (${created.delegate}) · Đang phân tích liên tục.`;

      const loop = () => {
        if (!camRunning || liveSignal.aborted || !camDetector) return;
        if (camVideo.readyState >= 2 && camVideo.currentTime !== camLastVideoTime) {
          camLastVideoTime = camVideo.currentTime;
          if (
            camVideo.videoWidth &&
            (camCanvas.width !== camVideo.videoWidth ||
              camCanvas.height !== camVideo.videoHeight)
          ) {
            camCanvas.width = camVideo.videoWidth;
            camCanvas.height = camVideo.videoHeight;
          }
          const ts = Math.max(camLastTs + 1, Math.round(performance.now()));
          camLastTs = ts;
          try {
            const { landmarks } = camDetector.detectForVideo(camVideo, ts);
            const points = landmarks[0] ?? [];
            const measured = measureProfileFrame(
              points,
              camCanvas.width,
              camCanvas.height,
              currentProfile,
              camSideIdx,
            );
            camSideIdx = measured.sideIdx;
            const tick = camTracker.push({
              time: ts / 1000,
              angle: measured.angle,
              cue: measured.cue,
            });
            drawSkeletonOverlay(
              camCtx,
              camCanvas.width,
              camCanvas.height,
              points,
              measured.side,
              currentProfile,
              measured.angle,
              tick.phase,
              measured.cue,
              camFacing === "user",
            );
            hudAngle.textContent =
              measured.angle != null ? `${Math.round(measured.angle)}°` : "—";
            hudPhase.textContent =
              currentProfile.phaseLabels[tick.phase] || "Đang theo dõi";
            hudReps.textContent = String(tick.count);
            if (tick.completedRep) {
              syncApplyButton(tick.count);
              const rep = tick.completedRep;
              hudCue.textContent = rep.cue
                ? `Rep #${rep.index}: ${rep.cue}`
                : rep.good
                  ? `Rep #${rep.index} · ${currentProfile.goodLabel} (${rep.peakAngle}°)`
                  : `Rep #${rep.index} · ${currentProfile.shallowLabel} (${rep.peakAngle}°)`;
              hudCue.classList.toggle("is-warn", Boolean(rep.cue) || !rep.good);
              hudCue.classList.toggle("is-good", !rep.cue && rep.good);
            } else if (measured.cue) {
              hudCue.textContent = measured.cue;
              hudCue.classList.add("is-warn");
              hudCue.classList.remove("is-good");
            } else if (measured.angle == null) {
              hudCue.textContent = "Đứng lùi lại để camera thấy rõ toàn bộ khớp tập.";
              hudCue.classList.remove("is-warn", "is-good");
            }
          } catch {
            // Skip transient frame decode glitch without dropping the live camera stream.
          }
        }
        camRaf = requestAnimationFrame(loop);
      };
      camRaf = requestAnimationFrame(loop);
    } catch (error) {
      if (acquiredStream) {
        for (const t of acquiredStream.getTracks()) t.stop();
        acquiredStream = null;
      }
      stopCamera();
      if (liveSignal.aborted) return;
      if (error?.name === "NotAllowedError") {
        status.textContent = "Bạn đã từ chối quyền camera. Hãy cấp quyền camera cho trình duyệt hoặc chuyển sang tab Video có sẵn.";
      } else if (error?.name === "NotFoundError") {
        status.textContent = "Không tìm thấy camera trên thiết bị này. Hãy chuyển sang tab Video có sẵn.";
      } else {
        status.textContent =
          error?.message || "Không bật được camera. Kiểm tra quyền truy cập và kết nối mạng.";
      }
    }
  }

  function resetVideo() {
    analysis?.abort();
    analysis = null;
    if (playbackFrame != null && video.cancelVideoFrameCallback) {
      video.cancelVideoFrameCallback(playbackFrame);
    }
    playbackFrame = null;
    result = null;
    video.pause();
    video.removeAttribute("src");
    video.load();
    if (url) URL.revokeObjectURL(url);
    url = null;
    preview.hidden = progress.hidden = true;
    summaryBox.replaceChildren();
    repChips.replaceChildren();
    if (mode === "upload") syncApplyButton(0);
    cancel.textContent = "Đóng";
    status.textContent = "";
  }

  function setMode(nextMode) {
    mode = nextMode;
    tabLive.setAttribute("aria-pressed", String(mode === "live"));
    tabUpload.setAttribute("aria-pressed", String(mode === "upload"));
    livePanel.hidden = mode !== "live";
    uploadPanel.hidden = mode !== "upload";
    status.textContent = "";
    if (mode === "upload") {
      stopCamera();
      syncApplyButton(result?.summary.count || 0);
    } else {
      analysis?.abort();
      syncApplyButton(camTracker.summary().count);
    }
  }

  function drawRecordedFrame(time) {
    if (!result) return;
    const index = Math.min(
      result.frames.length - 1,
      Math.max(0, Math.round((time - 0.05) / result.step)),
    );
    const frame = result.frames[index];
    const { width, height } = canvas;
    angleLabel.textContent =
      frame?.angle != null
        ? `${currentProfile.jointLabel} · ${Math.round(frame.angle)}°${frame.cue ? ` · ${frame.cue}` : ""}`
        : `${currentProfile.jointLabel} · Không đủ dữ liệu`;
    drawSkeletonOverlay(
      context,
      width,
      height,
      frame?.points,
      result.side,
      currentProfile,
      frame?.angle,
      frame?.phase,
      frame?.cue,
      false,
    );
  }

  function followPlayback() {
    if (!video.requestVideoFrameCallback || playbackFrame != null) return;
    playbackFrame = video.requestVideoFrameCallback((_, frame) => {
      playbackFrame = null;
      drawRecordedFrame(frame.mediaTime);
      if (!video.paused) followPlayback();
    });
  }

  video.addEventListener("play", followPlayback, options);
  video.addEventListener("seeked", () => drawRecordedFrame(video.currentTime), options);
  video.addEventListener(
    "timeupdate",
    () => {
      if (!video.requestVideoFrameCallback) drawRecordedFrame(video.currentTime);
    },
    options,
  );

  tabLive.addEventListener("click", () => setMode("live"), options);
  tabUpload.textContent = premium ? "Video có sẵn (≤ 60s)" : "Video có sẵn · Premium";
  tabUpload.addEventListener("click", () => {
    if (!premium) { stopCamera(); onPremium("video"); return; }
    setMode("upload");
  }, options);

  profileSelect.addEventListener(
    "change",
    () => {
      if (!premium && !freeProfiles.has(profileSelect.value)) {
        profileSelect.value = currentProfile.id;
        stopCamera();
        onPremium("camera");
        return;
      }
      requestedExerciseName = "";
      initialMatched = true;
      currentProfile = getExerciseProfile(profileSelect.value);
      syncProfileCopy();
      resetLiveTracker();
      if (mode === "upload" && result) {
        resetVideo();
        fileInput.value = "";
        status.textContent = `Đã đổi sang ${currentProfile.label}. Chọn lại video để phân tích theo bài mới.`;
      }
    },
    options,
  );

  camToggle.addEventListener(
    "click",
    () => {
      if (camRunning) {
        stopCamera();
        status.textContent = `Đã dừng camera · Ghi nhận ${camTracker.summary().count} rep.`;
      } else {
        startCamera();
      }
    },
    options,
  );

  camFlip.addEventListener(
    "click",
    () => {
      camFacing = camFacing === "user" ? "environment" : "user";
      if (camRunning) startCamera();
      else {
        status.textContent =
          camFacing === "user" ? "Đã chọn camera trước." : "Đã chọn camera sau.";
      }
    },
    options,
  );

  camReset.addEventListener("click", resetLiveTracker, options);

  fileInput.addEventListener(
    "change",
    async () => {
      const file = fileInput.files[0];
      resetVideo();
      if (!file) return;
      if (!file.size || file.size > maxBytes) {
        fileInput.value = "";
        status.textContent = "Chọn tệp video có dữ liệu, tối đa 150 MB.";
        return;
      }
      analysis = new AbortController();
      const scanSignal = analysis.signal;
      try {
        url = URL.createObjectURL(file);
        status.textContent = "Đang đọc video…";
        await waitForVideo(video, "loadeddata", scanSignal, () => {
          video.src = url;
        });
        if (!video.videoWidth || !Number.isFinite(video.duration) || video.duration <= 0) {
          throw new Error("Không đọc được thời lượng hoặc hình ảnh của video.");
        }
        if (video.duration > maxDurationSeconds) {
          throw new Error(
            `Video dài hơn ${maxDurationSeconds} giây. Hãy cắt ngắn rồi thử lại.`,
          );
        }

        progress.removeAttribute("value");
        progress.hidden = false;
        cancel.textContent = "Hủy phân tích";
        status.textContent = "Đang tải mô hình AI…";

        const scan = await scanRecordedVideo(
          video,
          currentProfile,
          scanSignal,
          progress,
          status,
        ).catch((error) => {
          if (scanSignal.aborted) throw error;
          throw new Error(
            "Không phân tích được video. Kiểm tra mạng, tải lại trang hoặc thử video khác.",
            { cause: error },
          );
        });

        if (scan.coverage < 8 || scan.coverage / scan.frames.length < 0.55) {
          throw new Error(
            `Không thấy đủ rõ khớp tập cho ${currentProfile.label}. ${currentProfile.cameraHint}`,
          );
        }

        const first = Math.max(0, scan.frames.findIndex(({ angle }) => angle != null));
        const start = scan.frames[first]?.time ?? 0.05;
        if (Math.abs(video.currentTime - start) > 0.001) {
          await waitForVideo(video, "seeked", scanSignal, () => {
            video.currentTime = start;
          });
        }
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        result = scan;
        preview.hidden = false;
        drawRecordedFrame(start);
        progress.hidden = true;
        cancel.textContent = "Đóng";

        const s = scan.summary;
        syncApplyButton(s.count);
        renderUploadSummary(s, currentProfile, summaryBox, repChips, (peakTime) => {
          video.pause();
          video.currentTime = peakTime;
        });
        status.textContent = `${s.count} rep ước tính · Đọc được ${scan.coverage}/${scan.frames.length} khung hình`;
      } catch (error) {
        if (scanSignal.aborted) return;
        fileInput.value = "";
        resetVideo();
        status.textContent = error.message;
      }
    },
    options,
  );

  use.addEventListener(
    "click",
    () => {
      if (count > 0) {
        stopCamera();
        applyReps(count);
      }
    },
    options,
  );

  dialog.querySelectorAll("[data-squat-close]").forEach((btn) =>
    btn.addEventListener("click", close, options),
  );
  dialog.addEventListener(
    "cancel",
    (event) => {
      event.preventDefault();
      close();
    },
    options,
  );
  dialog.addEventListener(
    "close",
    () => {
      if (!dialog.open) close();
    },
    options,
  );
  signal.addEventListener(
    "abort",
    () => {
      stopCamera();
      fileInput.value = "";
      resetVideo();
      if (dialog.open) dialog.close();
    },
    { once: true },
  );

  syncProfileCopy();
  setMode("live");
  dialog.showModal();
}

function renderUploadSummary(summary, profile, container, chipsContainer, onJump) {
  container.replaceChildren();
  chipsContainer.replaceChildren();

  const kpis = [
    [String(summary.count), "Rep ước tính"],
    [
      summary.count ? `${summary.goodCount}/${summary.count}` : "—",
      profile.goodLabel,
    ],
    [
      summary.bestPeak != null ? `${summary.bestPeak}°` : "—",
      profile.direction === "flex" ? "Góc sâu nhất" : "Góc đỉnh nhất",
    ],
  ];
  const grid = document.createElement("div");
  grid.className = "pose-kpi-grid";
  for (const [val, lbl] of kpis) {
    const tile = document.createElement("div");
    tile.className = "pose-kpi-tile";
    const strong = document.createElement("strong");
    strong.className = "mono-num";
    strong.textContent = val;
    const span = document.createElement("span");
    span.textContent = lbl;
    tile.append(strong, span);
    grid.append(tile);
  }
  container.append(grid);

  if (summary.count > 0) {
    const note = document.createElement("p");
    note.className = summary.topCue || summary.goodCount < summary.count
      ? "pose-feedback-note is-warn"
      : "pose-feedback-note is-good";
    note.textContent = summary.topCue
      ? `Góp ý form: ${summary.topCue}.`
      : summary.goodCount === summary.count
        ? `${profile.goodLabel} ở toàn bộ ${summary.count}/${summary.count} rep.`
        : `${summary.goodCount}/${summary.count} rep ${profile.goodLabel.toLowerCase()}, ${summary.count - summary.goodCount} rep ${profile.shallowLabel.toLowerCase()}.`;
    container.append(note);

    for (const rep of summary.reps) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = `pose-rep-chip mono-num ${rep.good && !rep.cue ? "is-good" : "is-warn"}`;
      chip.textContent = `#${rep.index} · ${rep.peakAngle}°`;
      chip.title = `Tua tới đỉnh rep #${rep.index} (${rep.peakTime.toFixed(1)}s)`;
      chip.addEventListener("click", () => onJump(rep.peakTime));
      chipsContainer.append(chip);
    }
  }
}
