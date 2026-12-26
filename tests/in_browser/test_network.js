// Tests of the network that says which form a word is (phone/network.js), against the same one in Python (tests/small_model.py).
import { Network } from '../../phone/network.js';
import its from './network_case.js';

const bytes = hex => new Uint8Array(hex.match(/../g).map(x => parseInt(x, 16))), hex = its => [...its].map(b => b.toString(16).padStart(2, '0')).join('');

function made(slowly) {
  const net = new Network();
  for (const [name, rows, columns, size, data, scale] of its.tables) net.load(name, rows, columns, size, bytes(data), bytes(scale));
  net.ready(its.layers, its.kinds, true, slowly);
  net.words(...its.words.map(bytes));
  return net;
}
function same(net) {
  const [ids, start, end, wants] = its.read, says = hex(net.read(bytes(ids), start, end, bytes(wants)));
  if (says !== its.says) throw new Error(`${says} isn't ${its.says}`);
}

export const tests = {
  'it says what the one in Python says'() { same(made(true)); },
  'and so does the quick one'() { if (!made(false).fast) throw new Error('this browser has no quick one'); same(made(false)); },
  'words are known by their numbers till they are forgotten'() {
    const net = made(false);
    net.words(...its.words.map(bytes));                // (the same ten again, as 10 to 19)
    same(net);
    net.forget();
    net.words(...its.words.map(bytes));
    same(net);
  },
};
