#pragma once
#include <cmath>
#include <cstdint>
#include <cstring>

namespace coco {
// Provisional operational limits; require independent labeled device data
// before treating the scores or the thresholds as calibrated reliability.
struct FruitPolicy {
  unsigned min_taps = 5;
  float min_score = 0.65f;
  float min_margin = 0.20f;
  float min_agreement = 0.80f;
};
enum class FruitState { Idle, Collecting, Processing, Accepted, Uncertain };
struct FruitResult {
  FruitState state;
  int class_id;  // -1 means no decision
  unsigned taps;
  float scores[3];  // mean model scores, not calibrated correctness probability
  float agreement;
  bool conflict=false;
};
// Single-owner feature/session API. I2S task owns only the raw PCM ring; it
// never writes the feature cache or interpreter. Feature/session calls stay
// on the model owner; simultaneous session/interpreter writes are unsupported.
template <typename FeatureType>
class TypedFruitSession {
 public:
  static constexpr unsigned kCapacity = 7;
  static constexpr unsigned kFeatureCount = 800;
  static constexpr unsigned kFeatureBytes = kFeatureCount * sizeof(FeatureType);
  explicit TypedFruitSession(FruitPolicy policy = {}) : policy_(policy) {}
  void begin(uint32_t fruit_id) {
    id_ = fruit_id; count_ = processed_ = last_seq_ = rejected_ = 0;
    paired_=false;
    for(float& value:legacySum_) value=0;
    has_seq_ = false; state_ = FruitState::Collecting;
    std::memset(features_, 0, sizeof(features_));
    std::memset(scores_, 0, sizeof(scores_));
  }
  bool enqueue(uint32_t fruit_id, uint32_t sequence, const FeatureType* features, bool quality_ok) {
    if (state_ != FruitState::Collecting || fruit_id != id_ || !features ||
        count_ >= kCapacity || (has_seq_ && sequence <= last_seq_)) return false;
    last_seq_ = sequence; has_seq_ = true;
    if (!quality_ok) { ++rejected_; return false; }
    std::memcpy(features_[count_++], features, kFeatureBytes);
    return true;
  }
  bool finish(uint32_t fruit_id) {
    if (state_ != FruitState::Collecting || fruit_id != id_) return false;
    state_ = FruitState::Processing;
    return true;
  }
  bool resume(uint32_t fruit_id) {
    if (fruit_id != id_ || state_ != FruitState::Processing || processed_ != count_ ||
        count_ >= kCapacity || result().state != FruitState::Uncertain) return false;
    state_ = FruitState::Collecting;
    return true;
  }
  const FeatureType* next() const {
    return state_ == FruitState::Processing && processed_ < count_ ? features_[processed_] : nullptr;
  }
  bool submit(const float* probabilities, const float* legacy=nullptr) {
    if (!next() || !probabilities) return false;
    if (processed_ && paired_!=(legacy!=nullptr)) return false;
    float secondSum=0;
    if(legacy) {
      for(int c=0;c<3;++c) {
        if (!std::isfinite(legacy[c]) || legacy[c]<0 || legacy[c]>1.01f) return false;
        secondSum+=legacy[c];
      }
      if (std::abs(secondSum-1.f)>0.001f) return false;
    }
    float sum=0;
    for (int c=0;c<3;++c) {
      if (!std::isfinite(probabilities[c]) || probabilities[c]<0 || probabilities[c]>1.01f) return false;
      sum+=probabilities[c];
    }
    if (!(sum>0) || (legacy && std::abs(sum-1.f)>0.001f)) return false;
    for(int c=0;c<3;++c) scores_[processed_][c]=probabilities[c]/sum;
    paired_=legacy!=nullptr;
    if(paired_) for(int c=0;c<3;++c) legacySum_[c]+=legacy[c]/secondSum;
    ++processed_; return true;
  }
  void fail() { if(state_==FruitState::Processing) state_=FruitState::Uncertain; }
  FruitResult result() {
    FruitResult r{state_,-1,processed_,{0,0,0},0};
    if(state_!=FruitState::Processing || processed_!=count_) return r;
    for(unsigned i=0;i<processed_;++i) for(int c=0;c<3;++c) r.scores[c]+=scores_[i][c]/processed_;
    int top=0; for(int c=1;c<3;++c) if(r.scores[c]>r.scores[top]) top=c;
    float second=0; for(int c=0;c<3;++c) if(c!=top && r.scores[c]>second) second=r.scores[c];
    unsigned agree=0;
    for(unsigned i=0;i<processed_;++i) {
      int winner=0; for(int c=1;c<3;++c) if(scores_[i][c]>scores_[i][winner]) winner=c;
      // A tie is not evidence for the lowest-numbered class.
      bool decisive=winner==top;
      if(paired_) for(int c=0;c<3;++c)
        if(c!=top && scores_[i][c]>=scores_[i][top]) decisive=false;
      if(decisive) ++agree;
    }
    r.agreement=processed_?float(agree)/processed_:0;
    // Spatial8k remains primary. Require the full ensemble to confirm its
    // mean winner. An exact tie in the second model never confirms a class.
    if(paired_) for(int c=0;c<3;++c)
      if(c!=top && legacySum_[c]>=legacySum_[top]) r.conflict=true;
    // With another tap available, never stop on a split primary vote.
    // At capacity the original 80% rule still requires six of seven.
    bool earlySplit=paired_ && processed_<kCapacity && agree!=processed_;
    bool accepted=!earlySplit && !r.conflict && processed_>=policy_.min_taps && r.scores[top]>=policy_.min_score &&
      r.scores[top]-second>=policy_.min_margin && r.agreement>=policy_.min_agreement;
    r.state=accepted?FruitState::Accepted:FruitState::Uncertain;
    r.class_id=accepted?top:-1;
    // Keep processing state to make repeated reads idempotent. next()==nullptr
    // prevents further inference and enqueue requires an explicit new begin().
    return r;
  }
  unsigned count() const { return count_; }
  unsigned rejected() const { return rejected_; }
 private:
  bool paired_=false;
  float legacySum_[3]={};
  FruitPolicy policy_;
  uint32_t id_=0,last_seq_=0;
  unsigned count_=0,processed_=0,rejected_=0;
  bool has_seq_=false;
  FruitState state_=FruitState::Idle;
  alignas(16) FeatureType features_[kCapacity][kFeatureCount]{};
  float scores_[kCapacity][3]{};
};
using FruitSession = TypedFruitSession<int8_t>;
using FloatFruitSession = TypedFruitSession<float>;
}
