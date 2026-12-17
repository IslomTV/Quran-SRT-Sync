/**
 * Quran SRT Sync - Frontend Application Logic
 * Audio synchronization, waveform generation, karaoke teleprompter, and SRT export.
 */

// Application State
const state = {
  sessionId: null,
  audioFile: null,
  srtFile: null,
  audioDuration: 0,
  entries: [],
  syncedEntries: [],
  mode: 'preserve',
  currentPlayingIdx: -1
};

// DOM Elements
const audioDropzone = document.getElementById('audioDropzone');
const audioInput = document.getElementById('audioInput');
const audioFileName = document.getElementById('audioFileName');
const audioBadge = document.getElementById('audioBadge');

const srtDropzone = document.getElementById('srtDropzone');
const srtInput = document.getElementById('srtInput');
const srtFileName = document.getElementById('srtFileName');
const srtBadge = document.getElementById('srtBadge');

const btnUploadFiles = document.getElementById('btnUploadFiles');
const uploadStatusText = document.getElementById('uploadStatusText');
const btnLoadSample = document.getElementById('btnLoadSample');

const playerCard = document.getElementById('playerCard');
const audioElement = document.getElementById('audioElement');
const waveformContainer = document.getElementById('waveformContainer');
const currentTimeDisplay = document.getElementById('currentTimeDisplay');
const totalDurationDisplay = document.getElementById('totalDurationDisplay');
const surahBadgeContainer = document.getElementById('surahBadgeContainer');
const surahBadge = document.getElementById('surahBadge');

// Settings
const modeBtns = document.querySelectorAll('.mode-btn');
const wordsPerSubContainer = document.getElementById('wordsPerSubContainer');
const wordsPerSub = document.getElementById('wordsPerSub');
const whisperModel = document.getElementById('whisperModel');
const startPad = document.getElementById('startPad');
const startPadVal = document.getElementById('startPadVal');
const endPad = document.getElementById('endPad');
const endPadVal = document.getElementById('endPadVal');
const globalOffset = document.getElementById('globalOffset');
const globalOffsetVal = document.getElementById('globalOffsetVal');
const minDur = document.getElementById('minDur');
const minDurVal = document.getElementById('minDurVal');
const preventOverlaps = document.getElementById('preventOverlaps');
const repetitionMode = document.getElementById('repetitionMode');
const btnStartSync = document.getElementById('btnStartSync');

// Progress & Results
const progressCard = document.getElementById('progressCard');
const progressBar = document.getElementById('progressBar');
const progressPercent = document.getElementById('progressPercent');
const progressStatus = document.getElementById('progressStatus');

const resultsCard = document.getElementById('resultsCard');
const statDuration = document.getElementById('statDuration');
const statSubtitles = document.getElementById('statSubtitles');
const statPauses = document.getElementById('statPauses');
const statShift = document.getElementById('statShift');
const btnDownloadSRT = document.getElementById('btnDownloadSRT');
const btnCopySRT = document.getElementById('btnCopySRT');
const subtitlesList = document.getElementById('subtitlesList');
const alignmentWarning = document.getElementById('alignmentWarning');
const bulkAudioDir = document.getElementById('bulkAudioDir');
const bulkSrtDir = document.getElementById('bulkSrtDir');
const bulkWhisperModel = document.getElementById('bulkWhisperModel');
const btnBulkScan = document.getElementById('btnBulkScan');
const btnBulkStart = document.getElementById('btnBulkStart');
const btnBulkStop = document.getElementById('btnBulkStop');
const bulkStatus = document.getElementById('bulkStatus');
const bulkProgress = document.getElementById('bulkProgress');
const bulkProgressText = document.getElementById('bulkProgressText');
const bulkProgressCount = document.getElementById('bulkProgressCount');
const bulkProgressBar = document.getElementById('bulkProgressBar');
const bulkMatchesPanel = document.getElementById('bulkMatchesPanel');
const bulkMatchesList = document.getElementById('bulkMatchesList');
const bulkIssues = document.getElementById('bulkIssues');
let bulkPairs = [];
let bulkRows = [];
let bulkStopRequested = false;
let activeBulkProgressId = null;

const sectionTabs = [...document.querySelectorAll('[role="tab"][aria-controls]')];
const generatorTab = document.getElementById('generatorTab');
const downloaderTab = document.getElementById('downloaderTab');
const sectionPanels = sectionTabs.map((tab) =>
  document.getElementById(tab.getAttribute('aria-controls'))
);
const singleSyncWorkflow = document.getElementById('singleSyncWorkflow');

function activateSectionTab(index, moveFocus = false) {
  sectionTabs.forEach((tab, tabIndex) => {
    const active = tabIndex === index;
    tab.setAttribute('aria-selected', String(active));
    tab.tabIndex = active ? 0 : -1;
    tab.classList.toggle('bg-slate-800', active);
    tab.classList.toggle('text-white', active);
    tab.classList.toggle('shadow-sm', active);
    tab.classList.toggle('text-slate-400', !active);
    sectionPanels[tabIndex].hidden = !active;
  });
  singleSyncWorkflow.hidden = sectionTabs[index].id !== 'bulkTab';
  if (moveFocus) sectionTabs[index].focus();
}

sectionTabs.forEach((tab, index) => {
  tab.addEventListener('click', () => activateSectionTab(index));
  tab.addEventListener('keydown', (event) => {
    let nextIndex;
    if (event.key === 'ArrowRight' || event.key === 'ArrowDown') {
      nextIndex = (index + 1) % sectionTabs.length;
    } else if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') {
      nextIndex = (index - 1 + sectionTabs.length) % sectionTabs.length;
    } else if (event.key === 'Home') {
      nextIndex = 0;
    } else if (event.key === 'End') {
      nextIndex = sectionTabs.length - 1;
    }
    if (nextIndex !== undefined) {
      event.preventDefault();
      activateSectionTab(nextIndex, true);
    }
  });
});

activateSectionTab(Math.max(0, sectionTabs.findIndex(
  (tab) => tab.getAttribute('aria-selected') === 'true'
)));


// =========================================================================
// Drag and Drop Setup
// =========================================================================

function setupDropzone(dropzone, input, onFileSelect) {
  dropzone.addEventListener('click', () => input.click());

  ['dragenter', 'dragover'].forEach(name => {
    dropzone.addEventListener(name, (e) => {
      e.preventDefault();
      dropzone.classList.add('border-brand-500', 'bg-slate-800');
    });
  });

  ['dragleave', 'drop'].forEach(name => {
    dropzone.addEventListener(name, (e) => {
      e.preventDefault();
      dropzone.classList.remove('border-brand-500', 'bg-slate-800');
    });
  });

  dropzone.addEventListener('drop', (e) => {
    if (e.dataTransfer.files.length) {
      onFileSelect(e.dataTransfer.files[0]);
    }
  });

  input.addEventListener('change', () => {
    if (input.files.length) {
      onFileSelect(input.files[0]);
    }
  });
}

setupDropzone(audioDropzone, audioInput, (file) => {
  state.audioFile = file;
  audioFileName.textContent = file.name;
  audioBadge.textContent = `${(file.size / (1024 * 1024)).toFixed(1)} MB`;
  audioBadge.classList.remove('hidden');
  checkUploadReady();
});

setupDropzone(srtDropzone, srtInput, (file) => {
  state.srtFile = file;
  srtFileName.textContent = file.name;
  srtBadge.textContent = `${(file.size / 1024).toFixed(1)} KB`;
  srtBadge.classList.remove('hidden');
  checkUploadReady();
});

function checkUploadReady() {
  if (state.audioFile && state.srtFile) {
    btnUploadFiles.disabled = false;
    btnUploadFiles.classList.remove('bg-slate-800', 'text-slate-500', 'cursor-not-allowed');
    btnUploadFiles.classList.add('bg-brand-600', 'hover:bg-brand-500', 'text-white', 'shadow-lg');
    uploadStatusText.textContent = "Both files selected. Click Upload & Parse to proceed.";
  }
}


// =========================================================================
// Settings Listeners
// =========================================================================

modeBtns.forEach(btn => {
  btn.addEventListener('click', () => {
    modeBtns.forEach(b => {
      b.classList.remove('active', 'border-brand-500', 'bg-brand-900/40', 'text-brand-300');
      b.classList.add('border-slate-700', 'bg-slate-800/40', 'text-slate-300');
    });
    btn.classList.add('active', 'border-brand-500', 'bg-brand-900/40', 'text-brand-300');
    btn.classList.remove('border-slate-700', 'bg-slate-800/40', 'text-slate-300');
    state.mode = btn.dataset.mode;

    if (state.mode === 'word') {
      wordsPerSubContainer.classList.remove('hidden');
    } else {
      wordsPerSubContainer.classList.add('hidden');
    }
  });
});

startPad.addEventListener('input', () => startPadVal.textContent = `${startPad.value} ms`);
endPad.addEventListener('input', () => endPadVal.textContent = `${endPad.value} ms`);
globalOffset.addEventListener('input', () => {
  const v = parseInt(globalOffset.value);
  globalOffsetVal.textContent = `${v > 0 ? '+' : ''}${v} ms`;
});
minDur.addEventListener('input', () => minDurVal.textContent = `${minDur.value} ms`);


// =========================================================================
// Bulk Synchronization
// =========================================================================

function setBulkButtonEnabled(button, enabled) {
  button.disabled = !enabled;
  button.classList.toggle('bg-brand-600', enabled);
  button.classList.toggle('hover:bg-brand-500', enabled);
  button.classList.toggle('text-white', enabled);
  button.classList.toggle('shadow-lg', enabled);
  button.classList.toggle('bg-slate-800', !enabled);
  button.classList.toggle('text-slate-500', !enabled);
  button.classList.toggle('cursor-not-allowed', !enabled);
}

function renderBulkIssues(issues) {
  bulkIssues.replaceChildren();
  issues.forEach((issue) => {
    const item = document.createElement('li');
    item.textContent = issue;
    bulkIssues.appendChild(item);
  });
  bulkIssues.classList.toggle('hidden', issues.length === 0);
}

btnBulkScan.addEventListener('click', async () => {
  const audioDir = bulkAudioDir.value.trim();
  const srtDir = bulkSrtDir.value.trim();
  if (!audioDir || !srtDir) {
    bulkStatus.textContent = 'Enter both folder paths before scanning.';
    return;
  }

  btnBulkScan.disabled = true;
  bulkAudioDir.disabled = true;
  bulkSrtDir.disabled = true;
  setBulkButtonEnabled(btnBulkStart, false);
  bulkStatus.textContent = 'Scanning MP3 files and matching Arabic SRTs...';
  bulkProgress.classList.add('hidden');
  bulkMatchesPanel.classList.add('hidden');
  renderBulkIssues([]);
  bulkMatchesList.replaceChildren();
  bulkPairs = [];
  bulkRows = [];

  try {
    const response = await fetch('/api/bulk/pairs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ audio_dir: audioDir, srt_dir: srtDir })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || 'Could not scan folders.');

    bulkPairs = data.matches;
    const visibleIssues = (data.issues || []).filter(
      (issue) => !/^No matching MP3 files? found for /i.test(issue)
    );
    renderBulkIssues(visibleIssues);
    bulkPairs.forEach((pair) => {
      const row = document.createElement('tr');
      const audioCell = document.createElement('td');
      const srtCell = document.createElement('td');
      const resultCell = document.createElement('td');
      audioCell.className = 'px-3 py-2 text-slate-200 font-mono';
      srtCell.className = 'px-3 py-2 text-slate-300 font-mono';
      resultCell.className = 'px-3 py-2 text-slate-400';
      audioCell.textContent = pair.audio_filename;
      srtCell.textContent = pair.srt_filename;
      resultCell.textContent = 'Waiting';
      row.append(audioCell, srtCell, resultCell);
      bulkMatchesList.appendChild(row);
      bulkRows.push(resultCell);
    });

    bulkMatchesPanel.classList.toggle('hidden', bulkPairs.length === 0);
    bulkStatus.textContent = bulkPairs.length
      ? `${bulkPairs.length} pair(s) ready. Output folder: ${data.output_dir}`
      : 'No matching audio/SRT pairs found.';
    setBulkButtonEnabled(btnBulkStart, bulkPairs.length > 0);
  } catch (error) {
    bulkStatus.textContent = `Folder scan failed: ${error.message}`;
  } finally {
    btnBulkScan.disabled = false;
    bulkAudioDir.disabled = false;
    bulkSrtDir.disabled = false;
  }
});

btnBulkStart.addEventListener('click', async () => {
  if (!bulkPairs.length) return;

  const audioDir = bulkAudioDir.value.trim();
  const srtDir = bulkSrtDir.value.trim();
  const selectedBulkModel = bulkWhisperModel.value;
  setBulkButtonEnabled(btnBulkStart, false);
  btnBulkStart.hidden = true;
  btnBulkStop.hidden = false;
  btnBulkStop.disabled = false;
  btnBulkScan.disabled = true;
  bulkAudioDir.disabled = true;
  bulkSrtDir.disabled = true;
  bulkWhisperModel.disabled = true;
  bulkProgress.classList.remove('hidden');
  bulkProgressBar.style.width = '0%';
  bulkProgressCount.textContent = `0 / ${bulkPairs.length}`;
  let succeeded = 0;
  let skipped = 0;
  let failed = 0;
  let cancelled = false;
  bulkStopRequested = false;

  for (let index = 0; index < bulkPairs.length; index += 1) {
    if (bulkStopRequested) {
      cancelled = true;
      break;
    }

    const pair = bulkPairs[index];
    bulkProgressText.textContent = `Processing ${pair.audio_filename} with ${pair.srt_filename}`;
    bulkRows[index].textContent = 'Synchronizing...';
    const progressId = crypto.randomUUID();
    activeBulkProgressId = progressId;
    let keepPollingProgress = true;
    const progressPoller = (async () => {
      while (keepPollingProgress) {
        try {
          const progressResponse = await fetch(
            `/api/bulk/progress/${encodeURIComponent(progressId)}`,
            { cache: 'no-store' }
          );
          if (progressResponse.ok) {
            const progress = await progressResponse.json();
            const stageProgress = Math.min(progress.step / progress.total, 1);
            const overallProgress = ((index + stageProgress) / bulkPairs.length) * 100;
            bulkRows[index].textContent =
              `${progress.message} (${Math.floor(stageProgress * 100)}%)`;
            if (!bulkStopRequested) {
              bulkProgressText.textContent =
                `Processing ${pair.audio_filename} — ${progress.message}`;
            }
            bulkProgressBar.style.width = `${overallProgress}%`;
            bulkProgressCount.textContent =
              `${index} / ${bulkPairs.length} complete · ${Math.floor(stageProgress * 100)}% current`;
          }
        } catch (error) {
          if (keepPollingProgress) console.warn('Bulk progress polling failed:', error);
        }
        await new Promise((resolve) => setTimeout(resolve, 500));
      }
    })();
    try {
      const response = await fetch('/api/bulk/synchronize', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          audio_dir: audioDir,
          srt_dir: srtDir,
          audio_filename: pair.audio_filename,
          srt_filename: pair.srt_filename,
          progress_id: progressId,
          mode: state.mode,
          words_per_sub: parseInt(wordsPerSub.value) || 1,
          whisper_model: selectedBulkModel,
          global_offset_ms: parseFloat(globalOffset.value),
          start_padding_ms: parseFloat(startPad.value),
          end_padding_ms: parseFloat(endPad.value),
          min_duration_ms: parseFloat(minDur.value),
          prevent_overlaps: preventOverlaps.checked,
          repetition_mode: repetitionMode ? repetitionMode.value : 'encompass'
        })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Synchronization failed.');

      if (data.status === 'cancelled') {
        cancelled = true;
        bulkRows[index].textContent = 'Cancelled; no output was saved for this file.';
        bulkRows[index].classList.remove('text-slate-400');
        bulkRows[index].classList.add('text-amber-300');
        break;
      }

      if (data.status === 'skipped') {
        skipped += 1;
        bulkRows[index].textContent = `Skipped: output already exists at ${data.output_path}`;
        bulkRows[index].classList.remove('text-slate-400');
        bulkRows[index].classList.add('text-slate-300');
        const completed = index + 1;
        const percent = Math.round((completed / bulkPairs.length) * 100);
        bulkProgressBar.style.width = `${percent}%`;
        bulkProgressCount.textContent = `${completed} / ${bulkPairs.length}`;
        continue;
      }

      succeeded += 1;
      bulkRows[index].textContent = data.stats.alignment_warning
        ? `Saved: ${data.output_path} — ${data.stats.alignment_warning}`
        : `Saved: ${data.output_path}`;
      bulkRows[index].classList.remove('text-slate-400');
      bulkRows[index].classList.add(data.stats.alignment_warning ? 'text-amber-300' : 'text-emerald-400');
    } catch (error) {
      failed += 1;
      bulkRows[index].textContent = `Failed: ${error.message}`;
      bulkRows[index].classList.remove('text-slate-400');
      bulkRows[index].classList.add('text-red-400');
    } finally {
      keepPollingProgress = false;
      await progressPoller;
      activeBulkProgressId = null;
    }

    const completed = index + 1;
    const percent = Math.round((completed / bulkPairs.length) * 100);
    bulkProgressBar.style.width = `${percent}%`;
    bulkProgressCount.textContent = `${completed} / ${bulkPairs.length}`;
  }

  bulkProgressText.textContent = cancelled
    ? `Stopped: ${succeeded} succeeded, ${skipped} skipped, ${failed} failed.`
    : `Finished: ${succeeded} succeeded, ${skipped} skipped, ${failed} failed.`;
  bulkStatus.textContent = cancelled
    ? 'Bulk synchronization stopped. Completed files were kept; the current file was not saved if it was cancelled.'
    : 'Bulk synchronization complete. Check each result and review any low-confidence warnings.';
  btnBulkStop.hidden = true;
  btnBulkStop.disabled = true;
  btnBulkStart.hidden = false;
  bulkStopRequested = false;
  btnBulkScan.disabled = false;
  bulkAudioDir.disabled = false;
  bulkSrtDir.disabled = false;
  bulkWhisperModel.disabled = false;
});

btnBulkStop.addEventListener('click', async () => {
  if (!activeBulkProgressId || bulkStopRequested) return;

  bulkStopRequested = true;
  btnBulkStop.disabled = true;
  bulkProgressText.textContent = 'Stop requested; waiting for the current alignment step to finish...';
  try {
    const response = await fetch(
      `/api/bulk/cancel/${encodeURIComponent(activeBulkProgressId)}`,
      { method: 'POST' }
    );
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || 'Could not stop bulk synchronization.');
  } catch (error) {
    bulkStopRequested = false;
    btnBulkStop.disabled = false;
    bulkStatus.textContent = `Stop request failed: ${error.message}`;
  }
});

[bulkAudioDir, bulkSrtDir].forEach((input) => {
  input.addEventListener('input', () => {
    bulkPairs = [];
    bulkRows = [];
    bulkMatchesList.replaceChildren();
    bulkMatchesPanel.classList.add('hidden');
    renderBulkIssues([]);
    bulkProgress.classList.add('hidden');
    setBulkButtonEnabled(btnBulkStart, false);
    bulkStatus.textContent = 'Folder paths changed. Find matching files again.';
  });
});

// =========================================================================
// CapCut Subtitle Timing
// =========================================================================

const capcutProjectsDir = document.getElementById('capcutProjectsDir');
const capcutSrtDir = document.getElementById('capcutSrtDir');
const capcutAudioDir = document.getElementById('capcutAudioDir');
const capcutAudioRemoveOld = document.getElementById('capcutAudioRemoveOld');
const capcutSkipInvalidDurations = document.getElementById('capcutSkipInvalidDurations');
const btnCapcutPreview = document.getElementById('btnCapcutPreview');
const btnCapcutApply = document.getElementById('btnCapcutApply');
const capcutStatus = document.getElementById('capcutStatus');
const capcutSummary = document.getElementById('capcutSummary');
const capcutIssues = document.getElementById('capcutIssues');
const capcutProjectsPanel = document.getElementById('capcutProjectsPanel');
const capcutProjectsList = document.getElementById('capcutProjectsList');
const btnCapcutAudioPreview = document.getElementById('btnCapcutAudioPreview');
const btnCapcutAudioApply = document.getElementById('btnCapcutAudioApply');
const capcutAudioStatus = document.getElementById('capcutAudioStatus');
const capcutAudioProgress = document.getElementById('capcutAudioProgress');
const capcutAudioProgressMessage = document.getElementById('capcutAudioProgressMessage');
const capcutAudioSummary = document.getElementById('capcutAudioSummary');
const capcutAudioIssues = document.getElementById('capcutAudioIssues');
const capcutAudioProjectsPanel = document.getElementById('capcutAudioProjectsPanel');
const capcutAudioProjectsList = document.getElementById('capcutAudioProjectsList');
const capcutInputs = [capcutProjectsDir, capcutSrtDir, capcutSkipInvalidDurations];
let capcutPreview = null;
let capcutBusy = false;
let capcutAudioPreview = null;
let capcutAudioBusy = false;

function setCapcutApplyEnabled(enabled) {
  btnCapcutApply.disabled = !enabled;
  btnCapcutApply.classList.toggle('bg-brand-600', enabled);
  btnCapcutApply.classList.toggle('hover:bg-brand-500', enabled);
  btnCapcutApply.classList.toggle('text-white', enabled);
  btnCapcutApply.classList.toggle('shadow-lg', enabled);
  btnCapcutApply.classList.toggle('bg-slate-800', !enabled);
  btnCapcutApply.classList.toggle('text-slate-500', !enabled);
  btnCapcutApply.classList.toggle('cursor-not-allowed', !enabled);
}

function formatCapcutTime(microseconds) {
  const milliseconds = Math.floor(microseconds / 1000);
  const hours = Math.floor(milliseconds / 3600000);
  const minutes = Math.floor((milliseconds % 3600000) / 60000);
  const seconds = Math.floor((milliseconds % 60000) / 1000);
  const millis = milliseconds % 1000;
  return `${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}.${String(millis).padStart(3, '0')}`;
}

function clearCapcutPreview(message = 'Settings changed. Preview again before applying.') {
  capcutPreview = null;
  setCapcutApplyEnabled(false);
  capcutSummary.classList.add('hidden');
  capcutIssues.classList.add('hidden');
  capcutProjectsPanel.classList.add('hidden');
  capcutProjectsList.replaceChildren();
  if (!capcutBusy) capcutStatus.textContent = message;
}

function renderCapcutPreview(data) {
  capcutPreview = data;
  const summaryItems = [
    ['Project pairs', data.summary.pairs],
    ['Eligible', data.summary.eligible],
    ['Blocked', data.summary.blocked],
    ['Folder issues', data.summary.issues]
  ];
  capcutSummary.replaceChildren();
  summaryItems.forEach(([label, value]) => {
    const card = document.createElement('div');
    card.className = 'rounded-lg border border-slate-800 bg-slate-800/50 px-3 py-2';
    const number = document.createElement('div');
    number.className = 'text-lg font-semibold text-white';
    number.textContent = String(value);
    const caption = document.createElement('div');
    caption.className = 'text-[10px] uppercase tracking-wider text-slate-400';
    caption.textContent = label;
    card.append(number, caption);
    capcutSummary.appendChild(card);
  });
  capcutSummary.classList.remove('hidden');

  const issues = [...(data.issues || [])];
  capcutIssues.replaceChildren();
  issues.forEach((issue) => {
    const item = document.createElement('p');
    item.className = 'mb-1 last:mb-0';
    item.textContent = issue;
    capcutIssues.appendChild(item);
  });
  capcutIssues.classList.toggle('hidden', issues.length === 0);

  capcutProjectsList.replaceChildren();
  data.projects.forEach((project) => {
    const row = document.createElement('tr');
    row.className = project.eligible ? 'bg-emerald-500/[0.03]' : 'bg-amber-500/[0.025]';

    const selectCell = document.createElement('td');
    selectCell.className = 'px-3 py-3 align-top';
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.className = 'capcut-project-select accent-brand-500';
    checkbox.value = project.number;
    checkbox.checked = project.eligible;
    checkbox.disabled = !project.eligible;
    checkbox.setAttribute('aria-label', `Select project ${project.project_name}`);
    checkbox.addEventListener('change', updateCapcutApplyButton);
    selectCell.appendChild(checkbox);

    const projectCell = document.createElement('td');
    projectCell.className = 'px-3 py-3 align-top';
    const projectName = document.createElement('div');
    projectName.className = 'font-medium text-slate-100';
    projectName.textContent = project.project_name;
    const srtName = document.createElement('div');
    srtName.className = 'mt-1 font-mono text-slate-400';
    srtName.textContent = project.srt_filename;
    projectCell.append(projectName, srtName);

    const textCell = document.createElement('td');
    textCell.className = 'px-3 py-3 align-top text-slate-300';
    const counts = project.subtitle_counts;
    textCell.textContent = `${counts.matched} matched / ${counts.srt} SRT / ${counts.capcut} CapCut` +
      (counts.split_groups ? ` · ${counts.split_groups} split group(s)` : '');

    const detailCell = document.createElement('td');
    detailCell.className = 'px-3 py-3 align-top';
    const status = document.createElement('span');
    status.className = project.eligible ? 'font-semibold text-emerald-400' : 'font-semibold text-amber-300';
    status.textContent = project.eligible ? 'Ready' : 'Blocked';
    detailCell.appendChild(status);

    const detailList = document.createElement('ul');
    detailList.className = 'mt-2 space-y-1 text-slate-400';
    project.matches.forEach((match) => {
      const item = document.createElement('li');
      item.className = 'text-slate-300';
      const capcutRange = match.split_count > 1
        ? `CapCut #${match.capcut_indices[0]}–#${match.capcut_indices[match.capcut_indices.length - 1]} (${match.split_count} split clips)`
        : `CapCut #${match.capcut_index}`;
      item.textContent = `SRT #${match.srt_index} → ${capcutRange} · ${formatCapcutTime(match.start)}–${formatCapcutTime(match.end)} · ${match.text}`;
      detailList.appendChild(item);
    });
    const resolutionSelects = [];
    const resolvePanel = document.createElement('div');
    resolvePanel.className = 'mt-2 space-y-2 rounded-lg border border-amber-500/30 bg-amber-500/[0.06] p-3';
    const resolveHeading = document.createElement('div');
    resolveHeading.className = 'text-sm font-semibold text-amber-200';
    resolveHeading.textContent = 'Choose the CapCut clips for each ambiguous SRT subtitle';
    resolvePanel.appendChild(resolveHeading);
    (project.unmatched_srt || []).forEach((subtitle) => {
      const item = document.createElement('li');
      const ambiguous = (project.ambiguous_matches || []).find(
        (match) => match.srt_index === subtitle.index
      );
      if (!ambiguous) {
        item.className = 'text-rose-300';
        item.textContent = `Unmatched SRT #${subtitle.index}: ${subtitle.text}`;
        detailList.appendChild(item);
        return;
      }

      item.className = 'flex flex-wrap items-center gap-2 text-amber-100';
      const label = document.createElement('label');
      label.className = 'text-sm';
      label.textContent = `SRT #${subtitle.index}:`;
      const select = document.createElement('select');
      select.className = 'rounded border border-slate-600 bg-slate-900 px-2 py-1 text-slate-100';
      select.setAttribute('aria-label', `Choose CapCut clips for SRT ${subtitle.index}`);
      ambiguous.candidates.forEach((group) => {
        const option = document.createElement('option');
        option.value = JSON.stringify(group);
        const range = group.length > 1
          ? `CapCut #${group[0]}–#${group[group.length - 1]} (${group.length} clips)`
          : `CapCut #${group[0]}`;
        option.textContent = range;
        select.appendChild(option);
      });
      resolutionSelects.push({ srtIndex: subtitle.index, select });
      label.appendChild(select);
      resolvePanel.appendChild(label);
    });
    if (resolutionSelects.length) {
      const resolveItem = document.createElement('div');
      resolveItem.className = 'mt-2';
      const resolveButton = document.createElement('button');
      resolveButton.type = 'button';
      resolveButton.className = 'rounded bg-amber-400 px-3 py-1.5 text-sm font-bold text-slate-950 hover:bg-amber-300';
      resolveButton.textContent = 'Confirm selected match(es)';
      resolveButton.addEventListener('click', async () => {
        setCapcutBusy(true);
        capcutStatus.textContent = 'Applying your choices to the read-only preview...';
        try {
          const updatedPreview = await postCapcutJson('/api/capcut/resolve', {
            preview_id: capcutPreview.preview_id,
            resolutions: resolutionSelects.map(({ srtIndex, select }) => ({
              number: project.number,
              srt_index: srtIndex,
              capcut_indices: JSON.parse(select.value)
            }))
          });
          capcutPreview = updatedPreview;
          renderCapcutPreview(updatedPreview);
        } catch (error) {
          capcutStatus.textContent = `Could not resolve matches: ${error.message}`;
        } finally {
          setCapcutBusy(false);
          updateCapcutApplyButton();
        }
      });
      const note = document.createElement('span');
      note.className = 'ml-2 text-xs text-slate-300';
      note.textContent = 'Preview only; no project file is changed.';
      resolveItem.append(resolveButton, note);
      resolvePanel.appendChild(resolveItem);
      detailCell.appendChild(resolvePanel);
    }
    (project.unmatched_capcut || []).forEach((subtitle) => {
      const item = document.createElement('li');
      item.className = 'text-amber-200';
      item.textContent = `Extra CapCut #${subtitle.index} stays unchanged (${formatCapcutTime(subtitle.start)}–${formatCapcutTime(subtitle.end)}): ${subtitle.text}`;
      detailList.appendChild(item);
    });
    [...project.warnings, ...project.blockers].forEach((warning) => {
      const item = document.createElement('li');
      item.className = project.blockers.includes(warning) ? 'text-rose-300' : 'text-amber-200';
      item.textContent = warning;
      detailList.appendChild(item);
    });
    if (detailList.childElementCount) {
      const details = document.createElement('details');
      details.className = 'mt-1';
      const summary = document.createElement('summary');
      summary.className = 'cursor-pointer text-slate-400 hover:text-white';
      summary.textContent = 'Review text matches and warnings';
      details.append(summary, detailList);
      detailCell.appendChild(details);
    }

    row.append(selectCell, projectCell, textCell, detailCell);
    capcutProjectsList.appendChild(row);
  });

  capcutProjectsPanel.classList.toggle('hidden', data.projects.length === 0);
  capcutStatus.textContent = data.summary.eligible
    ? `Preview complete. ${data.summary.eligible} project(s) are eligible; review details before applying.`
    : 'Preview complete. No projects are eligible with the current safety options.';
  updateCapcutApplyButton();
}

function updateCapcutApplyButton() {
  const selected = capcutProjectsList.querySelectorAll('.capcut-project-select:checked:not(:disabled)');
  setCapcutApplyEnabled(Boolean(
    capcutPreview && selected.length && !capcutBusy && !capcutAudioBusy
  ));
}

function setCapcutBusy(busy) {
  capcutBusy = busy;
  btnCapcutPreview.disabled = busy || capcutAudioBusy;
  capcutInputs.forEach((input) => {
    input.disabled = busy || capcutAudioBusy;
  });
  btnCapcutAudioPreview.disabled = busy || capcutAudioBusy;
  capcutAudioDir.disabled = busy || capcutAudioBusy;
  capcutAudioRemoveOld.disabled = busy || capcutAudioBusy;
  capcutProjectsList.querySelectorAll('.capcut-project-select').forEach((checkbox) => {
    const project = capcutPreview?.projects.find((item) => item.number === checkbox.value);
    checkbox.disabled = busy || !project?.eligible;
  });
  updateCapcutApplyButton();
  updateCapcutAudioApplyButton();
}

async function postCapcutJson(url, payload) {
  const response = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || 'Request failed.');
  return data;
}

btnCapcutPreview.addEventListener('click', async () => {
  const projectsDir = capcutProjectsDir.value.trim();
  const srtDir = capcutSrtDir.value.trim();
  if (!projectsDir || !srtDir) {
    capcutStatus.textContent = 'Enter both folder paths before previewing.';
    return;
  }
  capcutPreview = null;
  setCapcutBusy(true);
  setCapcutApplyEnabled(false);
  capcutStatus.textContent = 'Scanning CapCut projects and matching Arabic SRT files...';
  capcutProjectsPanel.classList.add('hidden');
  capcutSummary.classList.add('hidden');
  capcutIssues.classList.add('hidden');
  try {
    const data = await postCapcutJson('/api/capcut/preview', {
      projects_dir: projectsDir,
      srt_dir: srtDir,
      allow_overlaps: true,
      extend_project_duration: true,
      skip_invalid_durations: capcutSkipInvalidDurations.checked
    });
    renderCapcutPreview(data);
  } catch (error) {
    clearCapcutPreview(`Preview failed: ${error.message}`);
    capcutStatus.textContent = `Preview failed: ${error.message}`;
  } finally {
    setCapcutBusy(false);
    updateCapcutApplyButton();
  }
});

btnCapcutApply.addEventListener('click', async () => {
  if (!capcutPreview) return;
  const selected = [...capcutProjectsList.querySelectorAll('.capcut-project-select:checked:not(:disabled)')];
  const numbers = selected.map((checkbox) => checkbox.value);
  if (!numbers.length) {
    capcutStatus.textContent = 'Select at least one eligible project.';
    return;
  }
  const clipCount = selected.reduce((total, checkbox) => {
    const project = capcutPreview.projects.find((item) => item.number === checkbox.value);
    return total + (project?.subtitle_counts.updatable_capcut_clips || 0);
  }, 0);
  const skippedSrtCount = selected.reduce((total, checkbox) => {
    const project = capcutPreview.projects.find((item) => item.number === checkbox.value);
    return total + (project?.subtitle_counts.invalid_duration_srt || 0);
  }, 0);
  const skippedClipCount = selected.reduce((total, checkbox) => {
    const project = capcutPreview.projects.find((item) => item.number === checkbox.value);
    return total + (project?.subtitle_counts.matched_invalid_duration_capcut_clips || 0);
  }, 0);
  const confirmed = window.confirm(
    `Apply SRT timing to ${clipCount} CapCut clip(s) across ${numbers.length} project(s)?\n\n` +
    (skippedSrtCount
      ? `Timing for ${skippedSrtCount} invalid-duration SRT subtitle(s) will be skipped. ` +
        `${skippedClipCount} text-matched CapCut clip(s) will remain unchanged.\n\n`
      : '') +
    'This directly updates each selected draft_content.json without creating a backup. ' +
    'Unmatched CapCut subtitle clips remain unchanged. Review all overlap and duration warnings before continuing.'
  );
  if (!confirmed) return;

  setCapcutBusy(true);
  setCapcutApplyEnabled(false);
  capcutStatus.textContent = 'Applying timing updates...';
  try {
    const result = await postCapcutJson('/api/capcut/apply', {
      preview_id: capcutPreview.preview_id,
      selected_numbers: numbers
    });
    const completed = result.updated.map((item) => {
      const skipped = item.skipped_invalid_duration_subtitles || 0;
      const skippedClips = item.skipped_invalid_duration_clips || 0;
      const unmatchedSkipped = item.skipped_invalid_duration_unmatched_subtitles || 0;
      const skippedMessage = skipped
        ? `; skipped timing for ${skipped} invalid-duration SRT subtitle(s), leaving ${skippedClips} matched CapCut clip(s) unchanged${unmatchedSkipped ? `; ${unmatchedSkipped} invalid-duration subtitle(s) had no unique text match` : ''}`
        : '';
      return `${item.project_name}: updated ${item.updated_clips} CapCut clip(s) for ${item.updated_subtitles} SRT subtitle(s)${skippedMessage}; no backup created`;
    });
    const failures = (result.errors || []).map((item) =>
      `${item.project_name}: update failed — ${item.message}`
    );
    const appliedSkips = result.updated.reduce(
      (total, item) => total + (item.skipped_invalid_duration_subtitles || 0),
      0
    );
    capcutPreview = null;
    capcutProjectsList.querySelectorAll('.capcut-project-select').forEach((checkbox) => {
      checkbox.disabled = true;
    });
    capcutStatus.textContent = failures.length
      ? `Update partially complete: ${result.updated.length} project(s) updated; ${failures.length} failed. Run a new preview before retrying.`
      : appliedSkips
        ? `Update partially complete: ${result.updated.length} project(s) updated; timing skipped for ${appliedSkips} invalid-duration SRT subtitle(s). Matched CapCut clips were left unchanged.`
      : `Update complete: ${result.updated.length} project(s) updated. Run a new preview before any further update.`;
    capcutIssues.replaceChildren();
    [...completed, ...failures].forEach((line) => {
      const item = document.createElement('p');
      item.className = 'mb-1 last:mb-0';
      item.textContent = line;
      capcutIssues.appendChild(item);
    });
    capcutIssues.classList.toggle('hidden', completed.length + failures.length === 0);
  } catch (error) {
    clearCapcutPreview(`Apply failed: ${error.message}`);
    capcutStatus.textContent = `Apply failed: ${error.message} Run Preview again before retrying.`;
  } finally {
    setCapcutBusy(false);
    setCapcutApplyEnabled(false);
  }
});

function setCapcutAudioApplyEnabled(enabled) {
  btnCapcutAudioApply.disabled = !enabled;
  btnCapcutAudioApply.classList.toggle('bg-brand-600', enabled);
  btnCapcutAudioApply.classList.toggle('hover:bg-brand-500', enabled);
  btnCapcutAudioApply.classList.toggle('text-white', enabled);
  btnCapcutAudioApply.classList.toggle('shadow-lg', enabled);
  btnCapcutAudioApply.classList.toggle('bg-slate-800', !enabled);
  btnCapcutAudioApply.classList.toggle('text-slate-500', !enabled);
  btnCapcutAudioApply.classList.toggle('cursor-not-allowed', !enabled);
}

function clearCapcutAudioPreview(message = 'Settings changed. Preview again before applying.') {
  capcutAudioPreview = null;
  setCapcutAudioApplyEnabled(false);
  capcutAudioSummary.classList.add('hidden');
  capcutAudioIssues.classList.add('hidden');
  capcutAudioProjectsPanel.classList.add('hidden');
  capcutAudioProjectsList.replaceChildren();
  if (!capcutAudioBusy) capcutAudioStatus.textContent = message;
}

function setCapcutAudioBusy(busy, progressMessage = '') {
  capcutAudioBusy = busy;
  capcutAudioProgress.classList.toggle('hidden', !busy);
  if (busy && progressMessage) {
    capcutAudioProgressMessage.textContent = progressMessage;
    capcutAudioStatus.textContent = progressMessage;
  }
  btnCapcutAudioPreview.disabled = busy || capcutBusy;
  btnCapcutPreview.disabled = busy || capcutBusy;
  capcutInputs.forEach((input) => {
    input.disabled = busy || capcutBusy;
  });
  capcutAudioDir.disabled = busy || capcutBusy;
  capcutAudioRemoveOld.disabled = busy || capcutBusy;
  capcutAudioProjectsList.querySelectorAll('.capcut-audio-project-select').forEach((checkbox) => {
    const project = capcutAudioPreview?.projects.find((item) => item.number === checkbox.value);
    checkbox.disabled = busy || !project?.eligible;
  });
  updateCapcutApplyButton();
  updateCapcutAudioApplyButton();
}

function renderCapcutAudioPreview(data) {
  capcutAudioPreview = data;
  const summaryItems = [
    ['Project pairs', data.summary.pairs],
    ['Eligible', data.summary.eligible],
    ['Blocked', data.summary.blocked],
    ['Folder issues', data.summary.issues]
  ];
  capcutAudioSummary.replaceChildren();
  summaryItems.forEach(([label, value]) => {
    const card = document.createElement('div');
    card.className = 'rounded-lg border border-slate-800 bg-slate-800/50 px-3 py-2';
    const number = document.createElement('div');
    number.className = 'text-lg font-semibold text-white';
    number.textContent = String(value);
    const caption = document.createElement('div');
    caption.className = 'text-[10px] uppercase tracking-wider text-slate-400';
    caption.textContent = label;
    card.append(number, caption);
    capcutAudioSummary.appendChild(card);
  });
  capcutAudioSummary.classList.remove('hidden');

  capcutAudioIssues.replaceChildren();
  (data.issues || []).forEach((issue) => {
    const item = document.createElement('p');
    item.className = 'mb-1 last:mb-0';
    item.textContent = issue;
    capcutAudioIssues.appendChild(item);
  });
  capcutAudioIssues.classList.toggle('hidden', !(data.issues || []).length);

  capcutAudioProjectsList.replaceChildren();
  data.projects.forEach((project) => {
    const row = document.createElement('tr');
    row.className = project.eligible ? 'bg-emerald-500/[0.03]' : 'bg-amber-500/[0.025]';

    const selectCell = document.createElement('td');
    selectCell.className = 'px-3 py-3 align-top';
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.className = 'capcut-audio-project-select accent-brand-500';
    checkbox.value = project.number;
    checkbox.checked = project.eligible;
    checkbox.disabled = !project.eligible;
    checkbox.setAttribute('aria-label', `Select audio update for ${project.project_name}`);
    checkbox.addEventListener('change', updateCapcutAudioApplyButton);
    selectCell.appendChild(checkbox);

    const projectCell = document.createElement('td');
    projectCell.className = 'px-3 py-3 align-top';
    const projectName = document.createElement('div');
    projectName.className = 'font-medium text-slate-100';
    projectName.textContent = project.project_name;
    const audioName = document.createElement('div');
    audioName.className = 'mt-1 font-mono text-slate-300';
    audioName.textContent = project.audio_filename;
    const audioPath = document.createElement('div');
    audioPath.className = 'mt-1 break-all font-mono text-[10px] text-slate-500';
    audioPath.textContent = project.audio_path;
    projectCell.append(projectName, audioName, audioPath);

    const timingCell = document.createElement('td');
    timingCell.className = 'px-3 py-3 align-top text-slate-300';
    timingCell.textContent =
      `MP3 ${formatCapcutTime(project.audio_duration_us)} · ` +
      `audio end ${formatCapcutTime(project.audio_end_us)} · ` +
      `background ${formatCapcutTime(project.background_end_us)} → ` +
      formatCapcutTime(project.audio_end_us);

    const detailsCell = document.createElement('td');
    detailsCell.className = 'px-3 py-3 align-top';
    const status = document.createElement('span');
    status.className = project.eligible
      ? 'font-semibold text-emerald-400'
      : 'font-semibold text-amber-300';
    status.textContent = project.eligible ? 'Ready' : 'Blocked';
    detailsCell.appendChild(status);
    const details = document.createElement('ul');
    details.className = 'mt-2 space-y-1 text-slate-400';
    if (project.cleanup_old_local_audio) {
      const cleanup = document.createElement('li');
      cleanup.className = 'text-amber-200';
      const cleanupFiles = project.cleanup_audio_files || [];
      cleanup.textContent =
        `Will remove up to ${cleanupFiles.length} other project-local MP3 file(s) ` +
        `after checking project references${cleanupFiles.length ? `: ${cleanupFiles.join(', ')}` : ''}`;
      details.appendChild(cleanup);
    }
    [...(project.warnings || []), ...(project.blockers || [])].forEach((message) => {
      const item = document.createElement('li');
      item.className = (project.blockers || []).includes(message)
        ? 'text-rose-300'
        : 'text-amber-200';
      item.textContent = message;
      details.appendChild(item);
    });
    if (details.childElementCount) detailsCell.appendChild(details);

    row.append(selectCell, projectCell, timingCell, detailsCell);
    capcutAudioProjectsList.appendChild(row);
  });
  capcutAudioProjectsPanel.classList.toggle('hidden', data.projects.length === 0);
  capcutAudioStatus.textContent = data.summary.eligible
    ? `Audio preview complete. ${data.summary.eligible} project(s) are eligible; review the linked MP3 and background timing.`
    : 'Audio preview complete. No projects are eligible.';
  updateCapcutAudioApplyButton();
}

function updateCapcutAudioApplyButton() {
  const selected = capcutAudioProjectsList.querySelectorAll(
    '.capcut-audio-project-select:checked:not(:disabled)'
  );
  setCapcutAudioApplyEnabled(
    Boolean(capcutAudioPreview && selected.length && !capcutAudioBusy && !capcutBusy)
  );
}

btnCapcutAudioPreview.addEventListener('click', async () => {
  const projectsDir = capcutProjectsDir.value.trim();
  const audioDir = capcutAudioDir.value.trim();
  if (!projectsDir || !audioDir) {
    capcutAudioStatus.textContent = 'Enter both the CapCut projects folder and MP3 folder.';
    return;
  }
  capcutAudioPreview = null;
  setCapcutAudioBusy(
    true,
    'Scanning projects, probing MP3 durations, and checking background clips...'
  );
  setCapcutAudioApplyEnabled(false);
  capcutAudioProjectsPanel.classList.add('hidden');
  capcutAudioSummary.classList.add('hidden');
  capcutAudioIssues.classList.add('hidden');
  try {
    const data = await postCapcutJson('/api/capcut/audio/preview', {
      projects_dir: projectsDir,
      audio_dir: audioDir,
      remove_old_local_audio: capcutAudioRemoveOld.checked
    });
    renderCapcutAudioPreview(data);
  } catch (error) {
    clearCapcutAudioPreview(`Audio preview failed: ${error.message}`);
    capcutAudioStatus.textContent = `Audio preview failed: ${error.message}`;
  } finally {
    setCapcutAudioBusy(false);
    updateCapcutAudioApplyButton();
  }
});

btnCapcutAudioApply.addEventListener('click', async () => {
  if (!capcutAudioPreview) return;
  const selected = [
    ...capcutAudioProjectsList.querySelectorAll(
      '.capcut-audio-project-select:checked:not(:disabled)'
    )
  ];
  const numbers = selected.map((checkbox) => checkbox.value);
  if (!numbers.length) {
    capcutAudioStatus.textContent = 'Select at least one eligible project.';
    return;
  }
  const mp3Count = selected.length;
  const backgroundCount = selected.reduce((total, checkbox) => {
    const project = capcutAudioPreview.projects.find((item) => item.number === checkbox.value);
    return total + (project?.background_segments || 0);
  }, 0);
  const cleanupCount = selected.reduce((total, checkbox) => {
    const project = capcutAudioPreview.projects.find((item) => item.number === checkbox.value);
    return total + (project?.cleanup_audio_files?.length || 0);
  }, 0);
  const confirmed = window.confirm(
    `Link ${mp3Count} external MP3 file(s) and align ${backgroundCount} background clip(s)?\n\n` +
    (cleanupCount
      ? `Up to ${cleanupCount} other project-local MP3 file(s) will be removed after successful updates if no project JSON references them.\n\n`
      : '') +
    'Duplicate MP3 clips/materials will be replaced with one full-length clip; missing MP3 clips will be inserted. ' +
    'This directly updates the active draft, timeline drafts, and audio metadata without creating a backup. ' +
    'MP3 files are not copied. Subtitle text and timings are preserved. Close CapCut before continuing.'
  );
  if (!confirmed) return;

  setCapcutAudioBusy(true, 'Applying MP3 links and matching background timing...');
  setCapcutAudioApplyEnabled(false);
  try {
    const result = await postCapcutJson('/api/capcut/audio/apply', {
      preview_id: capcutAudioPreview.preview_id,
      selected_numbers: numbers
    });
    const completed = result.updated.map((item) => {
      const removed = item.removed_local_mp3_count
        ? `; removed ${item.removed_local_mp3_count} unreferenced project-local MP3 file(s)`
        : item.cleanup_message
          ? `; ${item.cleanup_message}`
          : '';
      return `${item.project_name}: linked ${item.audio_filename}, matched ${item.updated_background_segments} background clip(s) to the full audio range${removed}; no backup created`;
    });
    const failures = (result.errors || []).map((item) =>
      `${item.project_name}: update failed — ${item.message}`
    );
    capcutAudioPreview = null;
    capcutAudioProjectsList.querySelectorAll('.capcut-audio-project-select').forEach((checkbox) => {
      checkbox.disabled = true;
    });
    capcutAudioStatus.textContent = failures.length
      ? `Audio update partially complete: ${result.updated.length} project(s) updated; ${failures.length} failed. Run a new preview before retrying.`
      : `Audio update complete: ${result.updated.length} project(s) updated. Run a new preview before another update.`;
    capcutAudioIssues.replaceChildren();
    [...completed, ...failures].forEach((line) => {
      const item = document.createElement('p');
      item.className = 'mb-1 last:mb-0';
      item.textContent = line;
      capcutAudioIssues.appendChild(item);
    });
    capcutAudioIssues.classList.toggle('hidden', completed.length + failures.length === 0);
  } catch (error) {
    clearCapcutAudioPreview(`Audio apply failed: ${error.message}`);
    capcutAudioStatus.textContent = `Audio apply failed: ${error.message} Run Preview again before retrying.`;
  } finally {
    setCapcutAudioBusy(false);
    setCapcutAudioApplyEnabled(false);
  }
});

[capcutProjectsDir, capcutSrtDir].forEach((input) => {
  input.addEventListener('input', () => clearCapcutPreview());
});

[capcutProjectsDir, capcutAudioDir].forEach((input) => {
  input.addEventListener('input', () => clearCapcutAudioPreview());
});
capcutAudioRemoveOld.addEventListener('change', () => clearCapcutAudioPreview());
capcutSkipInvalidDurations.addEventListener('change', () => clearCapcutPreview());

// =========================================================================
// Quran SRT Generator
// =========================================================================

const btnLoadGeneratorOptions = document.getElementById('btnLoadGeneratorOptions');
const btnStartGenerator = document.getElementById('btnStartGenerator');
const generatorSurah = document.getElementById('generatorSurah');
const generatorReciter = document.getElementById('generatorReciter');
const generatorTranslation = document.getElementById('generatorTranslation');
const generatorDownloadAudio = document.getElementById('generatorDownloadAudio');
const generatorCleanTranslation = document.getElementById('generatorCleanTranslation');
const generatorAddNumbers = document.getElementById('generatorAddNumbers');
const generatorOptionsStatus = document.getElementById('generatorOptionsStatus');
const generatorOutputRoot = document.getElementById('generatorOutputRoot');
const generatorStatus = document.getElementById('generatorStatus');
const generatorProgressPanel = document.getElementById('generatorProgressPanel');
const generatorProgressText = document.getElementById('generatorProgressText');
const generatorProgressCount = document.getElementById('generatorProgressCount');
const generatorProgressBar = document.getElementById('generatorProgressBar');
const generatorLog = document.getElementById('generatorLog');
let generatorOptionsLoaded = false;
let generatorJobId = null;
let generatorLoadingOptions = false;
let generatorRunning = false;

for (let surahNumber = 1; surahNumber <= 114; surahNumber += 1) {
  const option = document.createElement('option');
  option.value = String(surahNumber);
  option.textContent = `Surah ${surahNumber}`;
  generatorSurah.appendChild(option);
}
const allSurahsOption = document.createElement('option');
allSurahsOption.value = 'all';
allSurahsOption.textContent = 'All surahs (1–114)';
generatorSurah.appendChild(allSurahsOption);

function setGeneratorBusy(busy) {
  generatorRunning = busy;
  btnStartGenerator.disabled = busy || !generatorOptionsLoaded;
  btnStartGenerator.classList.toggle('bg-sky-600', !busy && generatorOptionsLoaded);
  btnStartGenerator.classList.toggle('hover:bg-sky-500', !busy && generatorOptionsLoaded);
  btnStartGenerator.classList.toggle('text-white', !busy && generatorOptionsLoaded);
  btnStartGenerator.classList.toggle('bg-slate-800', busy || !generatorOptionsLoaded);
  btnStartGenerator.classList.toggle('text-slate-500', busy || !generatorOptionsLoaded);
  btnStartGenerator.classList.toggle('cursor-not-allowed', busy || !generatorOptionsLoaded);
  [
    generatorSurah,
    generatorReciter,
    generatorTranslation,
    generatorDownloadAudio,
    generatorCleanTranslation,
    generatorAddNumbers
  ].forEach((control) => {
    control.disabled = busy || (control !== generatorSurah && !generatorOptionsLoaded);
  });
  btnLoadGeneratorOptions.disabled = busy || generatorLoadingOptions;
}

function setSelectOptions(select, placeholder, options) {
  select.replaceChildren();
  const initial = document.createElement('option');
  initial.value = '';
  initial.textContent = placeholder;
  initial.disabled = true;
  initial.selected = true;
  select.appendChild(initial);
  options.forEach(({ value, label }) => {
    const option = document.createElement('option');
    option.value = value;
    option.textContent = label;
    select.appendChild(option);
  });
}

async function loadGeneratorOptions(forceRefresh = false) {
  if (generatorLoadingOptions || generatorRunning) return;
  generatorLoadingOptions = true;
  btnLoadGeneratorOptions.disabled = true;
  generatorOptionsStatus.textContent = 'Loading choices from Quran.com...';
  try {
    const suffix = forceRefresh ? '?refresh=true' : '';
    const response = await fetch(`/api/quran-generator/options${suffix}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || 'Could not load generator choices.');

    const oldReciter = generatorReciter.value;
    setSelectOptions(
      generatorReciter,
      'Choose a reciter',
      data.reciters.map((reciter) => ({
        value: String(reciter.id),
        label: `${reciter.name}${reciter.style ? ` (${reciter.style})` : ''} — ID ${reciter.id}`
      }))
    );
    setSelectOptions(
      generatorTranslation,
      'Choose a translation',
      data.translations.map((translation) => ({
        value: String(translation.id),
        label: `${translation.name}${translation.language ? ` — ${translation.language}` : ''}`
      }))
    );
    if ([...generatorReciter.options].some((option) => option.value === oldReciter)) {
      generatorReciter.value = oldReciter;
    } else if ([...generatorReciter.options].some((option) => option.value === '7')) {
      generatorReciter.value = '7';
    }
    generatorTranslation.value = String(data.default_translation_id);
    generatorOutputRoot.textContent = data.output_root;
    generatorOptionsLoaded = true;
    generatorOptionsStatus.textContent =
      `Loaded ${data.reciters.length} reciters and ${data.translations.length} translations.`;
  } catch (error) {
    generatorOptionsLoaded = false;
    generatorOptionsStatus.textContent = `Could not load choices: ${error.message}`;
  } finally {
    generatorLoadingOptions = false;
    setGeneratorBusy(generatorRunning);
  }
}

async function pollGeneratorJob(jobId) {
  while (generatorJobId === jobId) {
    try {
      const response = await fetch(`/api/quran-generator/status/${encodeURIComponent(jobId)}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Could not read generation status.');
      const percent = data.total
        ? Math.round((data.completed / data.total) * 100)
        : 0;
      generatorProgressCount.textContent = `${data.completed} / ${data.total}`;
      generatorProgressBar.style.width = `${percent}%`;
      generatorProgressText.textContent = data.current_surah
        ? `Generating Surah ${data.current_surah}...`
        : `${data.status[0].toUpperCase()}${data.status.slice(1)}`;
      generatorLog.textContent = data.log.join('\n');
      generatorLog.scrollTop = generatorLog.scrollHeight;
      if (data.output_root) generatorOutputRoot.textContent = data.output_root;

      if (['completed', 'partial', 'failed'].includes(data.status)) {
        const failures = data.failures.length;
        if (data.status === 'completed') {
          generatorStatus.textContent =
            `Generation complete: ${data.succeeded} surah(s) generated.`;
        } else if (data.status === 'partial') {
          generatorStatus.textContent =
            `Generation partially complete: ${data.succeeded} succeeded; ${failures} failed.`;
        } else {
          generatorStatus.textContent =
            `Generation failed: ${failures ? data.failures[0].message : 'see the log for details.'}`;
        }
        generatorStatus.className = `text-xs ${data.status === 'completed' ? 'text-emerald-400' : 'text-amber-300'}`;
        generatorJobId = null;
        setGeneratorBusy(false);
        return;
      }
    } catch (error) {
      generatorStatus.textContent = `Waiting for generation status: ${error.message}`;
    }
    await new Promise((resolve) => window.setTimeout(resolve, 1200));
  }
}

btnLoadGeneratorOptions.addEventListener('click', () => loadGeneratorOptions(true));
generatorTab.addEventListener('click', () => {
  if (!generatorOptionsLoaded) loadGeneratorOptions();
});

btnStartGenerator.addEventListener('click', async () => {
  if (!generatorOptionsLoaded || generatorRunning) return;
  if (!generatorReciter.value || !generatorTranslation.value) {
    generatorStatus.textContent = 'Choose a reciter and translation before generating.';
    return;
  }
  const allSurahs = generatorSurah.value === 'all';
  const surahDescription = allSurahs ? 'all 114 surahs' : `Surah ${generatorSurah.value}`;
  const output = generatorOutputRoot.textContent;
  const confirmed = window.confirm(
    `Generate ${surahDescription} using the selected reciter and translation?\n\n` +
    `Output root: ${output}\n` +
    'Existing CSV/SRT files with the same names will be overwritten without backups. ' +
    'Existing audio files will be skipped. Continue?'
  );
  if (!confirmed) return;

  generatorProgressPanel.classList.remove('hidden');
  generatorProgressBar.style.width = '0%';
  generatorProgressCount.textContent = '0 / 0';
  generatorLog.textContent = '';
  generatorStatus.className = 'text-xs text-slate-400';
  generatorStatus.textContent = 'Starting generator...';
  setGeneratorBusy(true);
  try {
    const job = await postCapcutJson('/api/quran-generator/start', {
      surah: allSurahs ? null : Number(generatorSurah.value),
      all_surahs: allSurahs,
      reciter_id: Number(generatorReciter.value),
      translation_id: Number(generatorTranslation.value),
      download_audio: generatorDownloadAudio.checked,
      clean_translation: generatorCleanTranslation.checked,
      add_numbers: generatorAddNumbers.checked
    });
    generatorJobId = job.job_id;
    generatorOutputRoot.textContent = job.output_root || generatorOutputRoot.textContent;
    generatorStatus.textContent = 'Generator started...';
    await pollGeneratorJob(job.job_id);
  } catch (error) {
    generatorStatus.className = 'text-xs text-rose-300';
    generatorStatus.textContent = `Could not start generator: ${error.message}`;
    setGeneratorBusy(false);
  }
});

const downloaderAction = document.getElementById('downloaderAction');
const downloaderReciterField = document.getElementById('downloaderReciterField');
const downloaderReciter = document.getElementById('downloaderReciter');
const downloaderOutputRootField = document.getElementById('downloaderOutputRootField');
const downloaderOutputRoot = document.getElementById('downloaderOutputRoot');
const downloaderFolderField = document.getElementById('downloaderFolderField');
const downloaderFolder = document.getElementById('downloaderFolder');
const downloaderAutoMetadata = document.getElementById('downloaderAutoMetadata');
const downloaderRemoveComments = document.getElementById('downloaderRemoveComments');
const downloaderRemovePersonalTags = document.getElementById('downloaderRemovePersonalTags');
const btnLoadDownloaderOptions = document.getElementById('btnLoadDownloaderOptions');
const downloaderOptionsStatus = document.getElementById('downloaderOptionsStatus');
const btnStartDownloader = document.getElementById('btnStartDownloader');
const downloaderStartLabel = document.getElementById('downloaderStartLabel');
const downloaderStatus = document.getElementById('downloaderStatus');
const downloaderProgressPanel = document.getElementById('downloaderProgressPanel');
const downloaderProgressText = document.getElementById('downloaderProgressText');
const downloaderProgressCount = document.getElementById('downloaderProgressCount');
const downloaderProgressBar = document.getElementById('downloaderProgressBar');
const downloaderLog = document.getElementById('downloaderLog');
let downloaderOptionsLoaded = false;
let downloaderLoadingOptions = false;
let downloaderRunning = false;
let downloaderJobId = null;

function updateDownloaderAction() {
  const isDownload = downloaderAction.value === 'download';
  downloaderReciterField.classList.toggle('hidden', !isDownload);
  downloaderOutputRootField.classList.toggle('hidden', !isDownload);
  downloaderFolderField.classList.toggle('hidden', isDownload);
  downloaderAutoMetadata.closest('label').classList.toggle('hidden', !isDownload);
  downloaderRemoveComments.closest('label').classList.toggle('hidden', isDownload);
  downloaderRemovePersonalTags.closest('label').classList.toggle('hidden', isDownload);
  downloaderStartLabel.textContent = isDownload ? 'Download' : 'Update tags';
}

function setDownloaderBusy(busy) {
  downloaderRunning = busy;
  const disabled = busy || (downloaderAction.value === 'download' && !downloaderOptionsLoaded);
  btnStartDownloader.disabled = disabled;
  btnStartDownloader.classList.toggle('bg-violet-600', !disabled);
  btnStartDownloader.classList.toggle('hover:bg-violet-500', !disabled);
  btnStartDownloader.classList.toggle('text-white', !disabled);
  btnStartDownloader.classList.toggle('bg-slate-800', disabled);
  btnStartDownloader.classList.toggle('text-slate-500', disabled);
  btnStartDownloader.classList.toggle('cursor-not-allowed', disabled);
  [
    downloaderAction,
    downloaderReciter,
    downloaderOutputRoot,
    downloaderFolder,
    downloaderAutoMetadata,
    downloaderRemoveComments,
    downloaderRemovePersonalTags
  ].forEach((control) => {
    control.disabled = busy || (control === downloaderReciter && !downloaderOptionsLoaded);
  });
  btnLoadDownloaderOptions.disabled = busy || downloaderLoadingOptions;
}

async function loadDownloaderOptions(forceRefresh = false) {
  if (downloaderLoadingOptions || downloaderRunning) return;
  downloaderLoadingOptions = true;
  btnLoadDownloaderOptions.disabled = true;
  downloaderOptionsStatus.textContent = 'Loading reciters from QuranicAudio...';
  try {
    const suffix = forceRefresh ? '?refresh=true' : '';
    const response = await fetch(`/api/quran-downloader/options${suffix}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || 'Could not load downloader options.');
    const oldReciter = downloaderReciter.value;
    setSelectOptions(
      downloaderReciter,
      'Choose a reciter',
      data.reciters.map(({ name }) => ({ value: name, label: name }))
    );
    if ([...downloaderReciter.options].some((option) => option.value === oldReciter)) {
      downloaderReciter.value = oldReciter;
    }
    if (!downloaderOutputRoot.value.trim()) {
      downloaderOutputRoot.value = data.output_root;
    }
    downloaderOptionsLoaded = true;
    downloaderOptionsStatus.textContent = `Loaded ${data.reciters.length} downloadable reciters.`;
  } catch (error) {
    downloaderOptionsLoaded = false;
    downloaderOptionsStatus.textContent = `Could not load reciters: ${error.message}`;
  } finally {
    downloaderLoadingOptions = false;
    setDownloaderBusy(downloaderRunning);
  }
}

async function pollDownloaderJob(jobId) {
  while (downloaderJobId === jobId) {
    try {
      const response = await fetch(`/api/quran-downloader/status/${encodeURIComponent(jobId)}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Could not read downloader status.');
      const percent = data.total ? Math.round((data.completed / data.total) * 100) : 0;
      downloaderProgressCount.textContent = `${data.completed} / ${data.total}`;
      downloaderProgressBar.style.width = `${percent}%`;
      downloaderProgressText.textContent = data.status === 'running'
        ? `Processing ${data.action === 'download' ? 'reciter downloads' : 'metadata'}...`
        : `${data.status[0].toUpperCase()}${data.status.slice(1)}`;
      downloaderLog.textContent = data.log.join('\n');
      downloaderLog.scrollTop = downloaderLog.scrollHeight;

      if (['completed', 'partial', 'failed'].includes(data.status)) {
        downloaderStatus.className =
          `text-xs ${data.status === 'completed' ? 'text-emerald-400' : data.status === 'partial' ? 'text-amber-300' : 'text-rose-300'}`;
        downloaderStatus.textContent = data.status === 'completed'
          ? `Operation complete. Files are in ${data.output_folder}.`
          : data.status === 'partial'
            ? `Operation partially complete. ${data.failures[0] || 'See the log for details.'}`
            : `Operation failed: ${data.failures[0] || 'see the log for details.'}`;
        downloaderJobId = null;
        setDownloaderBusy(false);
        return;
      }
    } catch (error) {
      downloaderStatus.textContent = `Waiting for downloader status: ${error.message}`;
    }
    await new Promise((resolve) => window.setTimeout(resolve, 900));
  }
}

btnLoadDownloaderOptions.addEventListener('click', () => loadDownloaderOptions(true));
downloaderTab.addEventListener('click', () => {
  if (!downloaderOptionsLoaded) loadDownloaderOptions();
});
downloaderAction.addEventListener('change', () => {
  updateDownloaderAction();
  setDownloaderBusy(downloaderRunning);
});
updateDownloaderAction();

btnStartDownloader.addEventListener('click', async () => {
  const action = downloaderAction.value;
  const reciterName = downloaderReciter.value;
  const folder = downloaderFolder.value.trim();
  const outputRoot = downloaderOutputRoot.value.trim();
  if (action === 'download' && (!downloaderOptionsLoaded || !reciterName)) {
    downloaderStatus.textContent = 'Load reciters and choose one before downloading.';
    return;
  }
  if (action === 'metadata' && !folder) {
    downloaderStatus.textContent = 'Enter an existing MP3 folder before updating metadata.';
    return;
  }
  if (action === 'download' && !outputRoot) {
    downloaderStatus.textContent = 'Enter the folder where you want to save the downloads.';
    return;
  }

  const description = action === 'download'
    ? `Download all 114 surahs for ${reciterName} into a new folder under:\n\n${outputRoot}`
    : `Update metadata for every Quran MP3 in this folder? The script expects exactly 114 MP3 files.\n\n${folder}`;
  const impact = action === 'download'
    ? 'Existing MP3 files will be skipped.'
    : 'This rewrites ID3 tags and cover art in the selected MP3 files.';
  if (!window.confirm(`${description}\n\n${impact}`)) return;

  downloaderProgressPanel.classList.remove('hidden');
  downloaderProgressBar.style.width = '0%';
  downloaderProgressCount.textContent = '0 / 0';
  downloaderLog.textContent = '';
  downloaderStatus.className = 'text-xs text-slate-400';
  downloaderStatus.textContent = 'Starting Quran downloader...';
  setDownloaderBusy(true);
  try {
    const job = await postCapcutJson('/api/quran-downloader/start', {
      action,
      reciter_name: action === 'download' ? reciterName : null,
      folder: action === 'metadata' ? folder : null,
      output_root: outputRoot,
      auto_update_metadata: downloaderAutoMetadata.checked,
      remove_comments: downloaderRemoveComments.checked,
      remove_personal_tags: downloaderRemovePersonalTags.checked
    });
    downloaderJobId = job.job_id;
    downloaderStatus.textContent = 'Quran downloader started...';
    await pollDownloaderJob(job.job_id);
  } catch (error) {
    downloaderStatus.className = 'text-xs text-rose-300';
    downloaderStatus.textContent = `Could not start Quran downloader: ${error.message}`;
    setDownloaderBusy(false);
  }
});
// =========================================================================
// File Upload & Sample Loader
// =========================================================================

btnUploadFiles.addEventListener('click', async () => {
  if (!state.audioFile || !state.srtFile) return;

  const formData = new FormData();
  formData.append('audio_file', state.audioFile);
  formData.append('srt_file', state.srtFile);

  uploadStatusText.textContent = "Uploading & extracting acoustic features...";
  btnUploadFiles.disabled = true;

  try {
    const res = await fetch('/api/upload', {
      method: 'POST',
      body: formData
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || 'Upload failed');
    }
    const data = await res.json();
    handleSessionLoaded(data);
  } catch (err) {
    alert(`Error: ${err.message}`);
    btnUploadFiles.disabled = false;
  }
});

btnLoadSample.addEventListener('click', async () => {
  btnLoadSample.textContent = "Loading Sample...";
  try {
    const res = await fetch('/api/load-sample');
    if (!res.ok) throw new Error('Failed to load sample');
    const data = await res.json();

    audioFileName.textContent = "al_fatiha.mp3 (Sample)";
    audioBadge.textContent = "Sample Audio";
    audioBadge.classList.remove('hidden');

    srtFileName.textContent = "al_fatiha_original.srt (Sample)";
    srtBadge.textContent = "Sample SRT";
    srtBadge.classList.remove('hidden');

    handleSessionLoaded(data);
  } catch (err) {
    alert(`Error: ${err.message}`);
  } finally {
    btnLoadSample.innerHTML = "<span>⚡</span> Load Sample (Al-Fatihah)";
  }
});

function handleSessionLoaded(data) {
  state.sessionId = data.session_id;
  state.audioDuration = data.audio_duration;
  state.entries = data.entries;

  // Show player card
  playerCard.classList.remove('hidden');
  audioElement.src = data.audio_url;

  if (data.surah_info) {
    surahBadge.textContent = `Surah ${data.surah_info.number}: ${data.surah_info.english_name} (${data.surah_info.arabic_name})`;
    surahBadgeContainer.classList.remove('hidden');
  } else {
    surahBadgeContainer.classList.add('hidden');
  }

  totalDurationDisplay.textContent = formatTime(data.audio_duration);

  // Render Waveform preview
  renderWaveform(data.waveform);

  // Enable Start Sync button
  btnStartSync.disabled = false;
  btnStartSync.classList.remove('bg-slate-800', 'text-slate-500', 'cursor-not-allowed');
  btnStartSync.classList.add('bg-gradient-to-r', 'from-brand-600', 'to-emerald-500', 'hover:from-brand-500', 'hover:to-emerald-400', 'text-white');
  uploadStatusText.textContent = `Loaded ${data.total_subtitles} subtitles. Ready to synchronize!`;
}

function renderWaveform(peaks) {
  waveformContainer.innerHTML = '';
  if (!peaks || !peaks.length) return;
  const max = Math.max(...peaks, 0.01);
  peaks.forEach((p, idx) => {
    const bar = document.createElement('div');
    const hPercent = Math.max(8, Math.round((p / max) * 100));
    bar.className = 'flex-1 bg-slate-700 hover:bg-brand-500 transition rounded-t-sm';
    bar.style.height = `${hPercent}%`;
    bar.dataset.index = idx;
    bar.title = `${((idx / peaks.length) * state.audioDuration).toFixed(1)}s`;
    bar.addEventListener('click', () => {
      const seekSec = (idx / peaks.length) * state.audioDuration;
      audioElement.currentTime = seekSec;
      audioElement.play();
    });
    waveformContainer.appendChild(bar);
  });
}


// =========================================================================
// Synchronization Trigger & Progress
// =========================================================================

btnStartSync.addEventListener('click', async () => {
  if (!state.sessionId) return;

  btnStartSync.disabled = true;
  progressCard.classList.remove('hidden');
  resultsCard.classList.add('hidden');

  let pct = 10;
  progressBar.style.width = `${pct}%`;
  progressPercent.textContent = `${pct}%`;
  progressStatus.textContent = "Analyzing acoustic spectrogram & voice activity...";

  const timer = setInterval(() => {
    if (pct < 85) {
      pct += 15;
      progressBar.style.width = `${pct}%`;
      progressPercent.textContent = `${pct}%`;
      if (pct === 40) progressStatus.textContent = "Phonetic ASR recognition & word timing extraction...";
      if (pct === 70) progressStatus.textContent = "Dynamic sequence alignment with Quranic text...";
      if (pct === 85) progressStatus.textContent = "Refining acoustic boundaries & applying subtitle timing adjustments...";
    }
  }, 1000);

  try {
    const res = await fetch('/api/synchronize', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        session_id: state.sessionId,
        mode: state.mode,
        words_per_sub: parseInt(wordsPerSub.value) || 1,
        whisper_model: whisperModel.value,
        global_offset_ms: parseFloat(globalOffset.value),
        start_padding_ms: parseFloat(startPad.value),
        end_padding_ms: parseFloat(endPad.value),
        min_duration_ms: parseFloat(minDur.value),
        prevent_overlaps: preventOverlaps.checked,
        repetition_mode: repetitionMode ? repetitionMode.value : 'encompass'
      })
    });

    clearInterval(timer);

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || 'Synchronization failed');
    }

    progressBar.style.width = `100%`;
    progressPercent.textContent = `100%`;
    progressStatus.textContent = "Synchronization complete!";

    const result = await res.json();
    setTimeout(() => {
      progressCard.classList.add('hidden');
      renderResults(result);
    }, 400);

  } catch (err) {
    clearInterval(timer);
    progressCard.classList.add('hidden');
    alert(`Sync Error: ${err.message}`);
  } finally {
    btnStartSync.disabled = false;
  }
});


// =========================================================================
// Results Rendering & Karaoke Teleprompter
// =========================================================================

function renderResults(result) {
  state.syncedEntries = result.synced_entries;
  resultsCard.classList.remove('hidden');

  if (result.stats.alignment_warning) {
    alignmentWarning.textContent = result.stats.alignment_warning;
    alignmentWarning.classList.remove('hidden');
  } else {
    alignmentWarning.textContent = '';
    alignmentWarning.classList.add('hidden');
  }

  // Stats
  statDuration.textContent = `${result.stats.audio_duration_sec}s`;
  statSubtitles.textContent = result.stats.total_subtitles;
  statPauses.textContent = result.stats.num_pauses_detected;
  statShift.textContent = `${result.stats.average_shift_sec > 0 ? '+' : ''}${result.stats.average_shift_sec}s`;

  // Download Link
  btnDownloadSRT.href = result.download_url;
  btnDownloadSRT.download = result.download_filename;

  // Render Subtitles
  subtitlesList.innerHTML = '';
  state.syncedEntries.forEach((entry, idx) => {
    const row = document.createElement('div');
    row.id = `sub-row-${idx}`;
    row.className = 'p-4 hover:bg-slate-800/40 transition cursor-pointer border-l-4 border-transparent flex flex-col sm:flex-row sm:items-center justify-between gap-3';
    if (entry.low_confidence) {
      row.classList.add('border-amber-500', 'bg-amber-950/20');
    }
    row.dataset.start = entry.start_sec;
    row.dataset.end = entry.end_sec;

    const shift = entry.shift_sec || 0;
    const shiftBadgeColor = Math.abs(shift) > 0.4 ? 'bg-amber-900/60 text-amber-400 border-amber-500/30' : 'bg-emerald-900/60 text-emerald-400 border-emerald-500/30';

    row.innerHTML = `
      <div class="flex items-center gap-3">
        <span class="text-xs font-mono font-bold text-slate-500 w-7">#${entry.index}</span>
        <div class="space-y-1.5">
          <div class="flex flex-wrap items-center gap-2">
            <div class="flex items-center gap-1.5 bg-brand-950/90 border border-brand-500/30 px-2.5 py-1 rounded-lg shadow-sm">
              <span class="text-[10px] font-semibold text-brand-400 uppercase tracking-wider">Updated:</span>
              <span class="text-xs font-mono font-bold text-brand-200">
                ${entry.start_str} &rarr; ${entry.end_str}
              </span>
            </div>
            <span class="text-[10px] font-mono px-2 py-0.5 rounded-full border ${shiftBadgeColor} font-medium">
              Δ ${shift > 0 ? '+' : ''}${shift.toFixed(3)}s
            </span>
            ${entry.low_confidence ? `
              <span class="text-[10px] font-semibold px-2 py-0.5 rounded-full border bg-amber-950/70 text-amber-300 border-amber-500/40">
                Review timing
              </span>
            ` : ''}
            ${entry.has_repetition ? `
              <span class="text-[10px] font-mono px-2 py-0.5 rounded-full border bg-purple-900/60 text-purple-300 border-purple-500/30 font-medium">
                🔁 Verse Repetition Encompassed
              </span>
            ` : ''}
          </div>
          ${entry.orig_start_str ? `
            <div class="flex items-center gap-2 text-[11px] font-mono text-slate-500">
              <span class="text-[10px] uppercase tracking-wider text-slate-600">Original SRT:</span>
              <span class="line-through text-slate-400/80">${entry.orig_start_str} &rarr; ${entry.orig_end_str}</span>
            </div>
          ` : ''}
        </div>
      </div>
      <div class="quran-text text-lg sm:text-xl text-slate-100 max-w-xl text-right">
        ${entry.text}
      </div>
    `;

    // Click row to seek audio
    row.addEventListener('click', () => {
      audioElement.currentTime = entry.start_sec;
      audioElement.play();
    });

    subtitlesList.appendChild(row);
  });
}


// =========================================================================
// Real-Time Audio Teleprompter & Karaoke Highlighting
// =========================================================================

audioElement.addEventListener('timeupdate', () => {
  const curTime = audioElement.currentTime;
  currentTimeDisplay.textContent = formatTime(curTime);

  if (!state.syncedEntries.length) return;

  // Find active subtitle
  let activeIdx = -1;
  for (let i = 0; i < state.syncedEntries.length; i++) {
    const e = state.syncedEntries[i];
    if (curTime >= e.start_sec && curTime <= e.end_sec) {
      activeIdx = i;
      break;
    }
  }

  if (activeIdx !== state.currentPlayingIdx) {
    // Remove old active
    if (state.currentPlayingIdx !== -1) {
      const oldRow = document.getElementById(`sub-row-${state.currentPlayingIdx}`);
      if (oldRow) {
        oldRow.classList.remove('active-karaoke');
      }
    }

    state.currentPlayingIdx = activeIdx;

    if (activeIdx !== -1) {
      const newRow = document.getElementById(`sub-row-${activeIdx}`);
      if (newRow) {
        newRow.classList.add('active-karaoke');
        // Auto scroll
        newRow.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }
    }
  }
});


// =========================================================================
// Copy to Clipboard
// =========================================================================

btnCopySRT.addEventListener('click', () => {
  if (!state.syncedEntries.length) return;
  let text = '';
  state.syncedEntries.forEach((e, idx) => {
    text += `${idx + 1}\n${e.start_str} --> ${e.end_str}\n${e.text}\n\n`;
  });
  navigator.clipboard.writeText(text).then(() => {
    btnCopySRT.innerHTML = '<span>✅</span> Copied!';
    setTimeout(() => {
      btnCopySRT.innerHTML = '<span>📋</span> Copy SRT';
    }, 2000);
  });
});


// Helper time formatter
function formatTime(sec) {
  if (isNaN(sec)) return "00:00.0";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  const ds = Math.floor((sec % 1) * 10);
  return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}.${ds}`;
}
