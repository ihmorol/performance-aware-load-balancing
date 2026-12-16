# The project, explained

Read these five files in order. Together they cover the whole project: the idea, the papers, the code, what we have measured so far, and the questions we expect.

1. [1-project.md](1-project.md): what we compare and how
2. [2-literature.md](2-literature.md): what the papers say and what we took from them
3. [3-code.md](3-code.md): how the code works, file by file
4. [4-results.md](4-results.md): what has run so far, on a laptop
5. [5-questions.md](5-questions.md): likely questions, short answers, and known problems

The whole method on one page, with the code file behind each step: [methodology.pdf](methodology.pdf) (also `methodology-preview.png` for slides, `methodology.svg` for editing, and `methodology.json`, the spec it is built from).

Written 2026-12-16 for the progress update on 2026-12-17. Code line numbers are for commit `d125620` on `main`. Paths in `3-code.md` start at `implementation/`.

Nothing here is an experiment result. Nothing has run on the cloud yet.

বাংলায়: এই পাঁচটা file ক্রমে পড়লে পুরো project বোঝা যাবে: idea, paper, code, এখন পর্যন্ত কী চালানো হয়েছে, আর সম্ভাব্য প্রশ্ন।

- [request-flow.pdf](request-flow.pdf): one request through every function, machine by machine.
- [run-flow.pdf](run-flow.pdf): one run inside its round, the two backends, and the analysis.
- Video: `paper/presentations/video/out/how-the-code-works.mp4` (render with `npm run render:code` in that folder).
