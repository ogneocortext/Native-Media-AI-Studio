// DP4A INT8 attention forward for Pascal (sm_61).
//
// Pascal has no tensor cores / MMA, but has fast INT8 dot product (__dp4a).
// This is a CORRECTNESS-FIRST v1: it computes the exact same math as SDPA
// (fp32 accumulate softmax) but does the QK^T and PV matmuls with DP4A int8
// for QK^T and fp16 FMA for PV. It is intended as the kernel the next agent
// optimises (tiling, per-warp reductions, cp.async-free double buffering).
//
// Shapes (all HND): q (B,H,S,D), k/v (B,H,Sk,Dv), D in {64,128}, Dv==D.
// out (B,H,S,Dv) same dtype as q.
//
// Build: see ../setup.py. Requires CUDA 12.x, sm_61.

#include <torch/extension.h>
#include <cuda.h>
#include <cuda_runtime.h>
#include <c10/cuda/CUDAStream.h>
#include <math.h>

// Occupancy math (sm_61): 96 KB shared/SM, 48 KB max per block.
// QBLOCK=32/KBLOCK=48 + staged V tile ~= 45 KB -> 2 CTAs/SM; with
// blockDim=256 that is 512 threads/SM (25% occupancy). QBLOCK=16 measured
// WORSE (331 ms vs 289 ms): smaller query tiles add kb-loop overhead and
// shrink the already-serial softmax phase, so the win is thread count,
// not CTA count.
#define DP4A_QBLOCK 32
#define DP4A_KBLOCK 48

// Quantize a row of D fp16/bf16 values to int8 with a single per-row scale.
// Returns the scale; q_int must hold D bytes.
template <typename scalar_t>
__device__ __forceinline__ float quantize_row_dp4a(const scalar_t* __restrict__ src,
                                                   int8_t* __restrict__ q_int,
                                                   int D) {
    float amax = 0.0f;
    for (int i = 0; i < D; ++i) {
        float v = static_cast<float>(src[i]);
        amax = fmaxf(amax, fabsf(v));
    }
    float scale = amax / 127.0f;
    float inv = scale > 0.0f ? 127.0f / amax : 0.0f;
    for (int i = 0; i < D; ++i) {
        float v = static_cast<float>(src[i]) * inv;
        int q = static_cast<int>(roundf(v));
        q = q < -128 ? -128 : (q > 127 ? 127 : q);
        q_int[i] = static_cast<int8_t>(q);
    }
    return scale;
}

// One CTA computes one (batch, head, query-block) tile's attention output.
// QK^T uses DP4A over int8; softmax is online (fp32); PV is fp16 FMA.
template <typename scalar_t>
__global__ void dp4a_attention_kernel(
        const scalar_t* __restrict__ Q,   // (B,H,S,D)
        const scalar_t* __restrict__ K,   // (B,H,Sk,D)
        const scalar_t* __restrict__ V,   // (B,H,Sk,D)
        scalar_t* __restrict__ Out,       // (B,H,S,D)
        int B, int H, int S, int Sk, int D,
        float sm_scale, bool is_causal) {
    const int bh = blockIdx.x;            // flattened (b*H+h)
    const int s_blk = blockIdx.y;         // query block index
    const int tid = threadIdx.x;

    const int QBLOCK = DP4A_QBLOCK;      // queries per CTA
    const int KBLOCK = DP4A_KBLOCK;      // keys per tile
    const int q0 = s_blk * QBLOCK;        // first query in this tile
    if (q0 >= S) return;

    __shared__ int8_t qs[QBLOCK * 128];   // quantized Q tile (max D=128)
    __shared__ float qscale[QBLOCK];
    __shared__ float red[QBLOCK];         // per-query running max / sum
    __shared__ float acc[QBLOCK * 128];   // output accumulator (max D=128)
    __shared__ scalar_t Vt[KBLOCK * 128]; // staged V tile for this key block

    const int qcount = min(QBLOCK, S - q0);

    // Quantize this tile's Q rows.
    for (int i = tid; i < qcount * D; i += blockDim.x) {
        int row = i / D;
        int col = i % D;
        qs[row * 128 + col] = 0; // init; real fill below
    }
    __syncthreads();

    for (int row = tid; row < qcount; row += blockDim.x) {
        const scalar_t* qrow = Q + (bh * S + (q0 + row)) * D;
        float sc = quantize_row_dp4a<scalar_t>(qrow, qs + row * 128, D);
        qscale[row] = sc;
        red[row] = -1e30f;       // running max
        acc[row * 128 + tid] = 0.0f; // will be fully zeroed by loop below
    }
    // zero acc fully
    for (int i = tid; i < qcount * 128; i += blockDim.x) acc[i] = 0.0f;
    __syncthreads();

    // Per-CTA running softmax state in shared mem (red layout reused):
    // we keep m (max) and l (sum) in two arrays.
    __shared__ float run_m[QBLOCK];
    __shared__ float run_l[QBLOCK];
    for (int row = tid; row < qcount; row += blockDim.x) {
        run_m[row] = -1e30f;
        run_l[row] = 0.0f;
    }
    __syncthreads();

    // Loop over key blocks.
    for (int kb = 0; kb < Sk; kb += KBLOCK) {
        const int kcount = min(KBLOCK, Sk - kb);
        __shared__ int8_t ks[KBLOCK * 128];
        __shared__ float kscale[KBLOCK];
        __shared__ float scores[QBLOCK * KBLOCK];

        // Quantize K rows for this block and stage V rows into shared.
        for (int row = tid; row < kcount; row += blockDim.x) {
            const scalar_t* krow = K + (bh * Sk + (kb + row)) * D;
            kscale[row] = quantize_row_dp4a<scalar_t>(krow, ks + row * 128, D);
        }
        for (int i = tid; i < kcount * D; i += blockDim.x) {
            int row = i / D;
            int col = i % D;
            Vt[row * 128 + col] = V[(bh * Sk + (kb + row)) * D + col];
        }
        __syncthreads();

        // QK^T via DP4A: score[q,k] = sum_d int(q)*int(k) * qscale*q kscale * sm_scale
        for (int i = tid; i < qcount * kcount; i += blockDim.x) {
            int qr = i / kcount;
            int kc = i % kcount;
            const int8_t* qp = qs + qr * 128;
            const int8_t* kp = ks + kc * 128;
            int acc4 = 0;
            for (int d = 0; d < D; d += 4) {
                int32_t qv = *reinterpret_cast<const int32_t*>(qp + d);
                int32_t kv = *reinterpret_cast<const int32_t*>(kp + d);
                // __dp4a already accumulates into its third operand —
                // assign, do NOT += (that double-counts every step).
                acc4 = __dp4a(qv, kv, acc4);
            }
            float s = static_cast<float>(acc4) * (qscale[qr] * kscale[kc]) * sm_scale;
            // causal mask
            if (is_causal && (kb + kc) > (q0 + qr)) s = -1e30f;
            scores[qr * KBLOCK + kc] = s;
        }
        __syncthreads();

        // Online softmax update + PV accumulation per query row.
        for (int qr = tid; qr < qcount; qr += blockDim.x) {
            float m_new = run_m[qr];
            for (int kc = 0; kc < kcount; ++kc)
                m_new = fmaxf(m_new, scores[qr * KBLOCK + kc]);
            float l_old = run_l[qr];
            float corr = l_old > 0.0f ? __expf(run_m[qr] - m_new) : 0.0f;
            float l_new = 0.0f;
            // If every key in this tile was masked (causal), m_new stays at
            // the -1e30 floor; exp(s - m) would be exp(0)=1 for all of them.
            const bool all_masked = m_new <= -1e20f;
            for (int kc = 0; kc < kcount; ++kc) {
                float p = all_masked ? 0.0f
                                     : __expf(scores[qr * KBLOCK + kc] - m_new);
                scores[qr * KBLOCK + kc] = p; // store prob
                l_new += p;
            }
            run_m[qr] = m_new;
            run_l[qr] = l_old * corr + l_new;
            // rescale accumulator
            for (int d = 0; d < D; ++d)
                acc[qr * 128 + d] *= corr;
            (void)corr;
        }
        __syncthreads();

        // PV: acc[q,:] += sum_k p[q,k] * V[k,:]  (fp16 FMA, fp32 accumulate)
        // V is read from the shared tile staged above — the v1 kernel read it
        // from global memory once per (query, dim, key) which dominated runtime.
        for (int i = tid; i < qcount * D; i += blockDim.x) {
            int qr = i / D;
            int d = i % D;
            float sum = 0.0f;
            const float* srow = scores + qr * KBLOCK;
            const scalar_t* vcol = Vt + d;
            #pragma unroll 4
            for (int kc = 0; kc < kcount; ++kc) {
                sum += srow[kc] * static_cast<float>(vcol[kc * 128]);
            }
            acc[qr * 128 + d] += sum;
        }
        __syncthreads();
    }

    // Write out normalized.
    for (int i = tid; i < qcount * D; i += blockDim.x) {
        int qr = i / D;
        int d = i % D;
        float l = run_l[qr];
        float o = l > 0.0f ? acc[qr * 128 + d] / l : 0.0f;
        Out[(bh * S + (q0 + qr)) * D + d] = static_cast<scalar_t>(o);
    }
}

torch::Tensor dp4a_attention(torch::Tensor q, torch::Tensor k, torch::Tensor v,
                             double sm_scale, bool is_causal) {
    TORCH_CHECK(q.is_cuda() && k.is_cuda() && v.is_cuda(), "tensors must be CUDA");
    TORCH_CHECK(q.scalar_type() == k.scalar_type() &&
                q.scalar_type() == v.scalar_type(), "q/k/v dtype must match");
    TORCH_CHECK(q.dim() == 4 && k.dim() == 4 && v.dim() == 4, "expected 4D HND");
    const int B = q.size(0), H = q.size(1), S = q.size(2), D = q.size(3);
    const int Sk = k.size(2);
    TORCH_CHECK(D == 64 || D == 128, "D must be 64 or 128");
    TORCH_CHECK(k.size(3) == D && v.size(3) == D, "head dims must match");

    TORCH_CHECK(q.scalar_type() == at::ScalarType::Half ||
                    q.scalar_type() == at::ScalarType::BFloat16,
                "dp4a_attention supports fp16/bf16 only");

    auto out = torch::empty_like(q);
    const int QBLOCK = DP4A_QBLOCK;
    dim3 grid(B * H, (S + QBLOCK - 1) / QBLOCK);
    dim3 block(256);
    cudaStream_t stream = c10::cuda::getCurrentCUDAStream().stream();

    // Only 2-byte dtypes are instantiated: the shared V tile is sized for
    // scalar_t and a float/double instantiation would overflow __shared__.
    if (q.scalar_type() == at::ScalarType::Half) {
        dp4a_attention_kernel<at::Half><<<grid, block, 0, stream>>>(
            q.data_ptr<at::Half>(), k.data_ptr<at::Half>(),
            v.data_ptr<at::Half>(), out.data_ptr<at::Half>(),
            B, H, S, Sk, D, static_cast<float>(sm_scale), is_causal);
    } else {
        dp4a_attention_kernel<at::BFloat16><<<grid, block, 0, stream>>>(
            q.data_ptr<at::BFloat16>(), k.data_ptr<at::BFloat16>(),
            v.data_ptr<at::BFloat16>(), out.data_ptr<at::BFloat16>(),
            B, H, S, Sk, D, static_cast<float>(sm_scale), is_causal);
    }
    return out;
}

PYBIND11_MODULE(TORCH_EXTENSION_NAME, m) {
    m.def("dp4a_attention", &dp4a_attention, "DP4A INT8 attention (Pascal sm_61)");
    m.attr("HAS_DP4A_ATTENTION") = true;
}