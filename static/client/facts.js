import { $ } from "./api.js";

const FACTS = [
  "Honey never spoils; edible honey has been found in ancient Egyptian tombs.",
  "Octopuses have three hearts and blue blood.",
  "Bananas are technically berries, but strawberries are not.",
  "A day on Venus is longer than its year.",
  "Giraffes have the same number of neck bones as humans: seven.",
  "Some animals, like certain squid and jellyfish, make their own light — it's called bioluminescence.",
  "The Eiffel Tower can grow about 15 cm taller in summer heat.",
  "Wombat droppings are cube-shaped.",
  "Relative to its size, the jaw's masseter is one of the strongest muscles in the human body.",
  "Sunlight takes about 8 minutes and 20 seconds to reach Earth.",
  "Ants take hundreds of tiny power naps throughout the day.",
  "Some of the oldest trees on Earth are over 4,800 years old.",
  "Cats can't taste sweetness; the gene for the sweet receptor doesn't work.",
  "A polar bear's skin is black, and its fur is actually transparent.",
  "Istanbul is one of the few major cities in the world that spans two continents.",
  "A small cumulus cloud can weigh as much as a herd of elephants.",
  "The number of possible chess games is greater than the number of atoms in the observable universe.",
  "Butterflies taste with their feet.",
  "The shortest war in history lasted about 38 minutes, between Britain and Zanzibar in 1896.",
  "The Moon moves about 3.8 cm farther from Earth every year.",
  "The human brain uses roughly 20 watts of power — about a dim light bulb.",
  "Coffee beans are actually seeds of a fruit.",
  "Water is one of the few substances that expands when it freezes, which is why ice floats.",
  "Olympus Mons on Mars is the tallest mountain in the solar system — about twice the height of Everest.",
  "Sharks have been around longer than trees.",
];

export function initFacts() {
  let lastIndex = -1;
  const textEl = $("#ft");
  const nextBtn = $("#nf");

  function showRandom() {
    let idx;
    do {
      idx = Math.floor(Math.random() * FACTS.length);
    } while (idx === lastIndex);
    lastIndex = idx;
    textEl.textContent = FACTS[idx];
  }

  nextBtn.addEventListener("click", showRandom);
  showRandom();
}
