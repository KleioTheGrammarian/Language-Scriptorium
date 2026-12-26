// Tests of writing Greek with any keyboard (phone/greek.js).
import { inGreek, marked } from '../../phone/greek.js';

const same = (a, b) => { if (a !== b) throw new Error(`${a} isn't ${b}`); };
const [ACUTE, GRAVE, ROOF, SMOOTH, ROUGH, IOTA, DOTS] = ['\u0301', '\u0300', '\u0342', '\u0313', '\u0314', '\u0345', '\u0308'];

export const tests = {
  'Latin letters come out as Greek'() {
    same(inGreek('logos'), 'λογος'); same(inGreek('Axilleus'), 'Αχιλλευς'); same(inGreek('qeos kai yuxh'), 'θεος και ψυχη');
    same(inGreek('logοσ'), 'λογος'); same(inGreek('λόγοςn'), 'λόγοσν'); same(inGreek('1, 2'), '1, 2');
  },
  'marks go on the last letter'() {
    same(marked('λο', ACUTE), 'λό'); same(marked('ω', ROUGH), 'ὡ'); same(marked(marked('ω', ROUGH), ROOF), 'ὧ'); same(marked(marked('ω', ROOF), ROUGH), 'ὧ');
    same(marked(marked(marked('ω', IOTA), ACUTE), SMOOTH), 'ᾤ'); same(marked(marked('ι', DOTS), ACUTE), 'ΐ'); same(marked('', ACUTE), ''); same(marked('λο ', ACUTE), 'λο ');
  },
  'one accent takes the place of another, and the same again takes it off'() {
    same(marked('ά', GRAVE), 'ὰ'); same(marked('ἀ', ROUGH), 'ἁ'); same(marked('ἅ', ACUTE), 'ἁ'); same(marked('ᾳ', IOTA), 'α');
  },
};
