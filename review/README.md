# Mini-NARS Chapter 4 Project

This project follows the Chapter 4 Mini-NARS structure:
- grammar with judgments and questions
- inheritance statements only: `<subject --> predicate>`
- truth values `%frequency;confidence%`
- budget values `$priority;durability$`
- buffer, memory, concept bags, inference engine, and working cycle

## Run in terminal

```bash
cd /mnt/data/mini_nars_ch4
python3 mini_nars_ch4.py examples/01_sample_experience.txt --snapshot
```

## Interactive mode

```bash
cd /mnt/data/mini_nars_ch4
python3 mini_nars_ch4.py --repl
```

Then type lines like:

```text
<bird --> animal>. %1.0;0.9% $0.8;0.9$
<robin --> bird>. %1.0;0.9% $0.8;0.9$
2
<robin --> animal>? $0.9;0.8$
20
print
```

## Good screenshots to take

1. The source code file open in your editor.
2. Running `01_sample_experience.txt` showing deduction of `<robin --> animal>`.
3. Running `02_revision_test.txt` showing revision of two beliefs about `<bird --> animal>`.
4. Running `03_variable_question.txt` showing a variable question `<? --> animal>?`.
5. Final memory snapshot.

## Notes

- The system is intentionally minimal and educational.
- It supports forward inference, backward inference, revision, and question answering.
- Some internal derived tasks may exist in memory even if they are not printed to the console.
