const MARKET_PROMO_DURATION = 52_000;
const stage = document.getElementById('marketPromoStage');
const playPauseButton = document.getElementById('playPauseButton');
const replayButton = document.getElementById('replayButton');
const fullscreenButton = document.getElementById('fullscreenButton');
const timelineProgress = document.getElementById('timelineProgress');
const elapsedTime = document.getElementById('elapsedTime');

let startedAt = performance.now();
let elapsed = 0;
let running = true;
let animationFrame = null;

function formatTime(milliseconds) {
    const seconds = Math.min(52, Math.floor(milliseconds / 1000));
    return `00:${String(seconds).padStart(2, '0')}`;
}

function updateTimeline(now) {
    if (!running) return;
    const current = Math.min(MARKET_PROMO_DURATION, elapsed + now - startedAt);
    timelineProgress.style.width = `${current / MARKET_PROMO_DURATION * 100}%`;
    elapsedTime.textContent = formatTime(current);
    if (current >= MARKET_PROMO_DURATION) {
        running = false;
        elapsed = MARKET_PROMO_DURATION;
        playPauseButton.textContent = 'Tekrar oynat';
        return;
    }
    animationFrame = requestAnimationFrame(updateTimeline);
}

function restartPromo() {
    if (animationFrame) cancelAnimationFrame(animationFrame);
    stage.classList.remove('playing', 'paused');
    void stage.offsetWidth;
    stage.classList.add('playing');
    elapsed = 0;
    startedAt = performance.now();
    running = true;
    playPauseButton.textContent = 'Duraklat';
    timelineProgress.style.width = '0%';
    elapsedTime.textContent = '00:00';
    animationFrame = requestAnimationFrame(updateTimeline);
}

function togglePlayback() {
    if (!running && elapsed >= MARKET_PROMO_DURATION) {
        restartPromo();
        return;
    }
    if (running) {
        elapsed = Math.min(MARKET_PROMO_DURATION, elapsed + performance.now() - startedAt);
        running = false;
        stage.classList.add('paused');
        playPauseButton.textContent = 'Devam et';
        if (animationFrame) cancelAnimationFrame(animationFrame);
        return;
    }
    startedAt = performance.now();
    running = true;
    stage.classList.remove('paused');
    playPauseButton.textContent = 'Duraklat';
    animationFrame = requestAnimationFrame(updateTimeline);
}

playPauseButton.addEventListener('click', togglePlayback);
replayButton.addEventListener('click', restartPromo);
fullscreenButton.addEventListener('click', async () => {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await stage.requestFullscreen();
});
document.addEventListener('fullscreenchange', () => {
    fullscreenButton.textContent = document.fullscreenElement
        ? 'Tam ekrandan çık'
        : 'Tam ekran';
});

const previewParameters = new URLSearchParams(window.location.search);
if (previewParameters.has('clean')) document.body.classList.add('clean-preview');
const frozenTime = Number(previewParameters.get('time'));
if (previewParameters.has('time') && Number.isFinite(frozenTime) && frozenTime >= 0) {
    const frozenMilliseconds = Math.min(MARKET_PROMO_DURATION, frozenTime * 1000);
    running = false;
    elapsed = frozenMilliseconds;
    playPauseButton.textContent = 'Devam et';
    timelineProgress.style.width = `${frozenMilliseconds / MARKET_PROMO_DURATION * 100}%`;
    elapsedTime.textContent = formatTime(frozenMilliseconds);
    requestAnimationFrame(() => {
        document.getAnimations().forEach(animation => {
            animation.currentTime = frozenMilliseconds;
            animation.pause();
        });
    });
} else {
    animationFrame = requestAnimationFrame(updateTimeline);
}
