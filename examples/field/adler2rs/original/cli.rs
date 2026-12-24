// Driver: cli [from=SUM] [reader] [SIZE...]; feeds stdin to the library.
use std::io::{BufReader, Read, Write};

fn main() {
    let mut input = Vec::new();
    std::io::stdin().read_to_end(&mut input).unwrap();
    let mut sum = adler2::Adler32::new();
    let mut rest: &[u8] = &input;
    for arg in std::env::args().skip(1) {
        if let Some(value) = arg.strip_prefix("from=") {
            sum = adler2::Adler32::from_checksum(value.parse::<u32>().unwrap());
        } else if arg == "reader" {
            let got = adler2::adler32(BufReader::new(&input[..])).unwrap();
            println!("reader={got}");
        } else {
            let size = arg.parse::<usize>().unwrap().min(rest.len());
            let (head, tail) = rest.split_at(size);
            sum.write_slice(head);
            println!("part={}", sum.checksum());
            rest = tail;
        }
    }
    sum.write_slice(rest);
    println!("{}", sum.checksum());
    println!("slice={}", adler2::adler32_slice(&input));
}
