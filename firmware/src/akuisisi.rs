use crate::model::JUMLAH_FITUR;
use crate::vektor_acuan::{JUMLAH_ACUAN, LABEL_ACUAN, VEKTOR_UJI};

pub struct SampelReplay {
    pub idx: usize,
    pub label_acuan: usize,
    pub fitur: &'static [f32; JUMLAH_FITUR],
}

pub fn ambil_cuplikan_replay(indeks: usize) -> SampelReplay {
    let i = indeks % JUMLAH_ACUAN;
    SampelReplay {
        idx: i,
        label_acuan: LABEL_ACUAN[i],
        fitur: &VEKTOR_UJI[i],
    }
}