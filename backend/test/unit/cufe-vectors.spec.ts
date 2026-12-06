import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { computeCufe, CufeInput, qrContent } from '../../src/invoices/cufe';

// Contract test: tools/dian_check (Python) reads the same file, so the API and the independent checker
// cannot disagree about a CUFE without CI failing. The first vector is the DIAN's own published example.
interface Vector {
  name: string;
  input: CufeInput;
  valOtroIm: string;
  cufe: string;
  qr: string;
}

const { vectors } = JSON.parse(readFileSync(join(__dirname, '../contracts/cufe-vectors.json'), 'utf8')) as {
  vectors: Vector[];
};

describe('CUFE contract vectors', () => {
  it('starts with the DIAN official example', () => {
    expect(vectors[0].cufe).toBe(
      '8bb918b19ba22a694f1da11c643b5e9de39adf60311cf179179e9b33381030bcd4c3c3f156c506ed5908f9276f5bd9b4',
    );
  });

  it.each(vectors.map((v) => [v.name, v] as const))('%s', (_name, v) => {
    const cufe = computeCufe(v.input);
    expect(cufe).toBe(v.cufe);
    expect(qrContent(v.input, cufe, v.valOtroIm)).toBe(v.qr);
  });
});
