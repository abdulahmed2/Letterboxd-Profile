document.getElementById('scrape-form').addEventListener('submit', function(e) {
  // 1. Show the loading overlay and hide the main content
  document.getElementById('main-content').style.opacity = '0';
  setTimeout(() => {
    document.getElementById('main-content').classList.add('hidden');
    document.getElementById('loading-overlay').classList.remove('hidden');
  }, 300);

  // 2. Setup the rotating film quotes
  const quotes = [
    '"I\'ll be back."<br><span class="text-sm not-italic text-[#445566]">— The Terminator</span>',
    '"May the Force be with you."<br><span class="text-sm not-italic text-[#445566]">— Star Wars</span>',
    '"Just keep swimming."<br><span class="text-sm not-italic text-[#445566]">— Finding Nemo</span>',
    '"Roads? Where we\'re going we don\'t need roads."<br><span class="text-sm not-italic text-[#445566]">— Back to the Future</span>',
    '"I feel the need... the need for speed."<br><span class="text-sm not-italic text-[#445566]">— Top Gun</span>',
    '"To infinity and beyond!"<br><span class="text-sm not-italic text-[#445566]">— Toy Story</span>',
    '"I\'m going to make him an offer he can\'t refuse."<br><span class="text-sm not-italic text-[#445566]">— The Godfather</span>'
  ];

  let quoteIndex = 0;
  const quoteEl = document.getElementById('loading-quote');

  // Change quote every 3.5 seconds
  setInterval(() => {
    quoteEl.style.opacity = '0'; // Fade out
    setTimeout(() => {
      quoteIndex = (quoteIndex + 1) % quotes.length;
      quoteEl.innerHTML = quotes[quoteIndex];
      quoteEl.style.opacity = '1'; // Fade in
    }, 500); 
  }, 3500);

  // 3. The Easter Egg: Change the title if it takes longer than 12 seconds
  setTimeout(() => {
    const titleEl = document.getElementById('loading-title');
    titleEl.style.opacity = '0';
    setTimeout(() => {
      titleEl.innerText = "Man, you've watched a lot of films...";
      titleEl.style.opacity = '1';
    }, 500);
  }, 12000);

});
