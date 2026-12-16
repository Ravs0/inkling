'use strict';
document.querySelector('[data-portrait]').innerHTML = `<svg class="inky" viewBox="0 0 112 104" aria-hidden="true" fill="none" stroke="#103e42" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
  <defs>
    <linearGradient id="glassBody" x1="0" y1="0" x2=".85" y2="1">
      <stop stop-color="#faffff" stop-opacity=".95"/>
      <stop offset=".42" stop-color="#69ddcd" stop-opacity=".48"/>
      <stop offset="1" stop-color="#299baf" stop-opacity=".72"/>
    </linearGradient>
  </defs>
  <g class="floatInk">
    <path fill="#239aaa" fill-opacity=".34" stroke-opacity=".36" d="M33 58Q23 79 13 70C2 61 2 83 20 84Q30 85 37 77C19 102 48 100 53 78Q58 100 70 94Q77 91 71 78Q93 94 101 76Q103 68 95 73Q82 79 78 59Z"/>
    <path fill="url(#glassBody)" stroke-opacity=".44" d="M26 55C14 16 43 8 56 8C85 8 94 31 85 56Q85 65 95 60C109 49 107 76 86 73Q81 73 75 69C94 86 74 94 65 78Q58 68 60 83C62 98 42 97 47 79Q48 71 42 78C29 95 17 82 33 69Q18 77 11 66Q6 54 15 60Q25 66 26 55Z"/>
    <path d="M34 29Q38 20 48 18" stroke="#ffffff" stroke-width="5"/>
    <path d="M72 24l1 1m4 4 1 2" stroke="#3aab9d" stroke-width="4"/>
    <g stroke="#de7968" stroke-width="4.5"><path d="M32 57h5m38 0h5"/></g>
    <g class="eyesInk" fill="#143940" stroke="none">
      <ellipse cx="41" cy="47" rx="5" ry="7"/><ellipse cx="71" cy="47" rx="5" ry="7"/>
      <g fill="white"><circle cx="42" cy="44" r="1.7"/><circle cx="72" cy="44" r="1.7"/></g>
    </g>
    <path class="smileInk" d="M51 56q5 6 10 0"/>
    <path class="joyInk" d="M34 49q7-12 14 0m16 0q7-12 14 0M49 55q7 17 14 0Z" fill="#164848"/>
    <path class="careInk" d="M33 36q7 0 12-6m21 0q5 6 12 6M51 60q5-6 10 0"/>
    <path class="sleepInk" d="M34 47q7 9 14 0m16 0q7 9 14 0m-23 9h2"/>
    <g class="thinkInk"><path d="M34 34l11 3m20-4 10-3M52 58h7"/><circle cx="92" cy="29" r="2" fill="#fff"/><circle cx="101" cy="20" r="4" fill="#fff"/></g>
    <path class="sparkInk" fill="#ffd686" d="M95 5l3 10 9 3-9 3-3 10-3-10-9-3 9-3Z"/>
  </g>
</svg>
`;
