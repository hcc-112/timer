/* Y2K Cyber-Glossy Interactive Application Engine */

document.addEventListener('DOMContentLoaded', () => {
    // 1. Draggable Retro OS Window Mechanic
    const windowHeader = document.getElementById('window-header');
    const retroWindow = document.getElementById('retro-window');

    let isDragging = false;
    let currentX = 0;
    let currentY = 0;
    let initialX = 0;
    let initialY = 0;
    let xOffset = 0;
    let yOffset = 0;

    windowHeader.addEventListener('mousedown', dragStart);
    document.addEventListener('mousemove', drag);
    document.addEventListener('mouseup', dragEnd);

    // Touch support for mobile devices
    windowHeader.addEventListener('touchstart', dragStart, { passive: true });
    document.addEventListener('touchmove', drag, { passive: false });
    document.addEventListener('touchend', dragEnd);

    function dragStart(e) {
        let clientX, clientY;
        if (e.type === 'touchstart') {
            clientX = e.touches[0].clientX;
            clientY = e.touches[0].clientY;
        } else {
            clientX = e.clientX;
            clientY = e.clientY;
        }

        initialX = clientX - xOffset;
        initialY = clientY - yOffset;
        
        // Ensure dragging only starts if we clicked header bar
        if (e.target === windowHeader || windowHeader.contains(e.target)) {
            isDragging = true;
        }
    }

    function drag(e) {
        if (!isDragging) return;

        let clientX, clientY;
        if (e.type === 'touchmove') {
            clientX = e.touches[0].clientX;
            clientY = e.touches[0].clientY;
            // Prevent screen scrolling when dragging on touch devices
            e.preventDefault();
        } else {
            clientX = e.clientX;
            clientY = e.clientY;
            e.preventDefault();
        }

        currentX = clientX - initialX;
        currentY = clientY - initialY;

        xOffset = currentX;
        yOffset = currentY;

        // Smooth translate3d transformation
        retroWindow.style.transform = `translate3d(${currentX}px, ${currentY}px, 0)`;
    }

    function dragEnd() {
        isDragging = false;
    }


    // 2. Retro Audio Player Visualizer Simulation
    const visBars = document.querySelectorAll('.vis-bar');
    const playBtn = document.getElementById('play-btn');
    const pauseBtn = document.getElementById('pause-btn');
    const stopBtn = document.querySelector('.stop-btn');
    const timeReadout = document.querySelector('.time-readout');
    const trackText = document.querySelector('.track-text');

    let isPlaying = true; // Plays by default matching "active" class on play-btn
    let visualizerInterval = null;
    let timerInterval = null;
    let currentSeconds = 102; // Start from 01:42 (102 seconds)
    const totalSeconds = 270; // 04:30 (270 seconds)

    // Start visuals immediately since Play is active on load
    startVisualizer();
    startTimer();

    playBtn.addEventListener('click', () => {
        if (isPlaying) return;
        isPlaying = true;
        playBtn.classList.add('active');
        pauseBtn.classList.remove('active');
        trackText.style.animationPlayState = 'running';
        startVisualizer();
        startTimer();
    });

    pauseBtn.addEventListener('click', () => {
        if (!isPlaying) return;
        isPlaying = false;
        pauseBtn.classList.add('active');
        playBtn.classList.remove('active');
        trackText.style.animationPlayState = 'paused';
        stopVisualizer();
        stopTimer();
    });

    stopBtn.addEventListener('click', () => {
        isPlaying = false;
        playBtn.classList.remove('active');
        pauseBtn.classList.remove('active');
        trackText.style.animationPlayState = 'paused';
        
        // Reset Visualizer
        stopVisualizer();
        visBars.forEach(bar => bar.style.height = '10%');

        // Reset Timer
        stopTimer();
        currentSeconds = 0;
        updateTimeReadout();
    });

    function startVisualizer() {
        if (visualizerInterval) clearInterval(visualizerInterval);
        visualizerInterval = setInterval(() => {
            visBars.forEach(bar => {
                // Generate random height between 20% and 100%
                const randomHeight = Math.floor(Math.random() * 81) + 20;
                bar.style.height = `${randomHeight}%`;
            });
        }, 150);
    }

    function stopVisualizer() {
        if (visualizerInterval) {
            clearInterval(visualizerInterval);
            visualizerInterval = null;
        }
    }

    function startTimer() {
        if (timerInterval) clearInterval(timerInterval);
        timerInterval = setInterval(() => {
            if (currentSeconds < totalSeconds) {
                currentSeconds++;
                updateTimeReadout();
            } else {
                currentSeconds = 0; // Loop track
            }
        }, 1000);
    }

    function stopTimer() {
        if (timerInterval) {
            clearInterval(timerInterval);
            timerInterval = null;
        }
    }

    function updateTimeReadout() {
        const displayMin = Math.floor(currentSeconds / 60).toString().padStart(2, '0');
        const displaySec = (currentSeconds % 60).toString().padStart(2, '0');
        const totalMin = Math.floor(totalSeconds / 60).toString().padStart(2, '0');
        const totalSec = (totalSeconds % 60).toString().padStart(2, '0');
        timeReadout.textContent = `${displayMin}:${displaySec} / ${totalMin}:${totalSec}`;
    }


    // 3. Mini Hover Interaction effects
    const ctaPrimary = document.querySelector('.btn-primary');
    
    // Add micro-scanline flash on hover for CTA Button
    ctaPrimary.addEventListener('mouseenter', () => {
        ctaPrimary.style.letterSpacing = '1px';
    });

    ctaPrimary.addEventListener('mouseleave', () => {
        ctaPrimary.style.letterSpacing = '0px';
    });
});
