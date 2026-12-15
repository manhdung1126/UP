"use strict";

(() => {
  // Local demonstration videos & step-by-step start/end stills from docs/assets/.
  // Source videos: wger (CC BY-SA 4.0, author Goulart, transcoded silent H.264 MP4).
  // Source stills: free-exercise-db (Unlicense).
  const VIDEO_BY_SOURCE_ID = {
    "Barbell_Bench_Press_-_Medium_Grip": {
      file: "wger-73",
      credit: "wger · Goulart · CC BY-SA 4.0",
    },
    Dumbbell_Bench_Press: {
      file: "wger-75",
      credit: "wger · Goulart · CC BY-SA 4.0",
    },
    "Barbell_Incline_Bench_Press_-_Medium_Grip": {
      file: "wger-538",
      credit: "wger · Goulart · CC BY-SA 4.0",
    },
    Dumbbell_Shoulder_Press: {
      file: "wger-567",
      credit: "wger · Goulart · CC BY-SA 4.0",
    },
    Side_Lateral_Raise: {
      file: "wger-348",
      credit: "wger · Goulart · CC BY-SA 4.0",
    },
    Face_Pull: {
      file: "wger-222",
      credit: "wger · Goulart · CC BY-SA 4.0",
    },
    Dumbbell_Bicep_Curl: {
      file: "wger-92",
      credit: "wger · Goulart · CC BY-SA 4.0",
    },
    Hammer_Curls: {
      file: "wger-272",
      credit: "wger · Goulart · CC BY-SA 4.0",
    },
    Barbell_Curl: {
      file: "wger-91",
      credit: "wger · Goulart · CC BY-SA 4.0",
    },
    "Triceps_Pushdown_-_Rope_Attachment": {
      file: "wger-659",
      credit: "wger · Goulart · CC BY-SA 4.0",
    },
    Triceps_Pushdown: {
      file: "wger-659",
      credit: "wger · Goulart · CC BY-SA 4.0",
      note: "Video minh họa biến thể dây thừng (Rope Pushdown) — động tác khóa khuỷu tay tương tự.",
    },
    Seated_Cable_Rows: {
      file: "wger-512",
      credit: "wger · Goulart · CC BY-SA 4.0",
      note: "Video minh họa biến thể Seated Row tay cầm hẹp.",
    },
    Pullups: {
      file: "wger-477",
      credit: "wger · Goulart · CC BY-SA 4.0",
      note: "Video minh họa biến thể Pull-up có trợ lực máy.",
    },
    Barbell_Squat: {
      file: "wger-257",
      credit: "wger · Goulart · CC BY-SA 4.0",
      note: "Video minh họa biến thể Barbell Front Squat (cùng quỹ đạo hạ hông–gối).",
    },
    Leg_Press: {
      file: "wger-371",
      credit: "wger · Goulart · CC BY-SA 4.0",
    },
    Romanian_Deadlift: {
      file: "wger-507",
      credit: "wger · Goulart · CC BY-SA 4.0",
    },
    Lying_Leg_Curls: {
      file: "wger-365",
      credit: "wger · Goulart · CC BY-SA 4.0",
    },
    Standing_Calf_Raises: {
      file: "wger-622",
      credit: "wger · Goulart · CC BY-SA 4.0",
    },
  };

  const IMAGE_SOURCE_IDS = new Set([
    "Barbell_Bench_Press_-_Medium_Grip",
    "Dumbbell_Bench_Press",
    "Barbell_Incline_Bench_Press_-_Medium_Grip",
    "Pushups",
    "Wide-Grip_Lat_Pulldown",
    "Seated_Cable_Rows",
    "Bent_Over_Barbell_Row",
    "Pullups",
    "Dumbbell_Shoulder_Press",
    "Side_Lateral_Raise",
    "Face_Pull",
    "Dumbbell_Bicep_Curl",
    "Hammer_Curls",
    "Barbell_Curl",
    "Triceps_Pushdown",
    "Triceps_Pushdown_-_Rope_Attachment",
    "Close-Grip_Barbell_Bench_Press",
    "Barbell_Squat",
    "Leg_Press",
    "Romanian_Deadlift",
    "Lying_Leg_Curls",
    "Standing_Calf_Raises",
    "Crunches",
    "Hanging_Leg_Raise",
  ]);

  function getExerciseMedia(exercise) {
    const sourceId = exercise?.sourceId || "";
    const videoEntry = VIDEO_BY_SOURCE_ID[sourceId] || null;
    const hasImages = IMAGE_SOURCE_IDS.has(sourceId);
    const encoded = encodeURIComponent(sourceId);
    return {
      videoSrc: videoEntry ? `/exercise-assets/videos/${videoEntry.file}.mp4` : null,
      posterSrc: videoEntry ? `/exercise-assets/videos/${videoEntry.file}.jpg` : null,
      videoNote: videoEntry?.note || null,
      videoCredit: videoEntry?.credit || null,
      images: hasImages
        ? [
            `/exercise-assets/exercises/${encoded}/0.jpg`,
            `/exercise-assets/exercises/${encoded}/1.jpg`,
          ]
        : [],
    };
  }

  window.UP_EXERCISE_MEDIA = {
    getExerciseMedia,
    VIDEO_BY_SOURCE_ID,
    IMAGE_SOURCE_IDS,
  };
})();
