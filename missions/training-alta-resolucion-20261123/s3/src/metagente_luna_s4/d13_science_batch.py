"""Source-bound D13 fixtures, distinct per-case operations and controls."""
from __future__ import annotations
def _a(n,variant,fixture): return {"case_id":f"MGL5-INF-{n:04d}","variant":variant,"fixture":fixture}
def _case(n,normal,negative,boundary,provenance):
 return {"case_id":f"MGL5-INF-{n:04d}","capability_id":"d13_scientific","arguments":_a(n,"normal",normal),"fixture_provenance":provenance,"negative_fixture":_a(n,"negative",negative),"boundary_fixture":_a(n,"boundary",boundary),"negative_expect":f"d13-{n:04d}-negative","boundary_expect":f"d13-{n:04d}-boundary"}
CASES=[
_case(603,{"reference":100.0,"estimate":103.0},{"reference":None,"estimate":1.0},{"reference":0.0,"estimate":0.0},"SOURCE_0603_RELATIVE_ERROR_NORMALIZATION_AND_ZERO_REFERENCE_BRANCH"),
_case(604,{"x":1e16,"delta":1.0},{"x":0.0,"delta":1.0},{"x":1e16,"delta":1.0},"SOURCE_0604_CATASTROPHIC_CANCELLATION_STABLE_EQUIVALENT_FORM"),
_case(605,{"a":50000,"b":50000,"bits":32},{"a":1,"b":1,"bits":7},{"a":32767,"b":1,"bits":16},"SOURCE_0605_FIXED_WIDTH_INTEGER_OVERFLOW_DETECTION"),
_case(606,{"a":1e-20,"b":1e-20},{"a":"tiny","b":1e-20},{"a":1e-30,"b":1e-20},"SOURCE_0606_FLOAT32_UNDERFLOW_AND_PRECISION_LOSS"),
_case(610,{"matrix":[[1.0,2.0],[2.0,4.0]]},{"matrix":[[1.0,2.0],[3.0]]},{"matrix":[[1.0,1.0],[1.0,1.0+1e-15]]},"SOURCE_0610_SINGULAR_MATRIX_AND_NEAR_SINGULARITY_DETECTION"),
_case(612,{"matrix":[[0.0,2.0,1.0],[1.0,1.0,0.0],[2.0,0.0,1.0]]},{"matrix":[[1.0,2.0],[2.0,4.0]]},{"matrix":[[0.0,1.0],[1.0,0.0]]},"SOURCE_0612_PARTIAL_PIVOTING_LU_RECONSTRUCTION"),
_case(613,{"matrix":[[1.0,1.0],[1.0,0.0],[0.0,1.0]]},{"matrix":[[1.0,2.0],[2.0,4.0],[3.0,6.0]]},{"matrix":[[1.0],[0.0]]},"SOURCE_0613_RECTANGULAR_QR_ORTHOGONALITY_AND_TRIANGULAR_FACTOR"),
_case(614,{"diagonal":[2.0,3.0,5.0]},{"diagonal":[]},{"diagonal":[4.0,4.0,4.0]},"SOURCE_0614_KNOWN_DIAGONAL_MATRIX_EIGENVALUE_SPECTRUM"),
_case(615,{"matrix":[[4.0,1.0],[2.0,3.0]]},{"matrix":[[1.0,2.0],[2.0,4.0]]},{"matrix":[[1.0,0.0],[0.0,1.0]]},"SOURCE_0615_MATRIX_CONDITION_NUMBER_WITH_DECLARED_INFINITY_NORM"),
_case(617,{"initial":0.0,"iterations":12},{"initial":1.0,"iterations":0},{"initial":-2.0,"iterations":50},"SOURCE_0617_NEWTON_DIVERGENCE_MUST_NOT_REPORT_LAST_ITERATE_AS_ROOT"),
_case(619,{"x0":1.0,"x1":2.0,"tolerance":1e-10,"max_iterations":50},{"x0":1.0,"x1":1.0,"tolerance":1e-10,"max_iterations":50},{"x0":1.0,"x1":1.5,"tolerance":1e-8,"max_iterations":50},"SOURCE_0619_SECANT_METHOD_CONVERGENCE_OR_EXPLICIT_NONCONVERGENCE"),
_case(622,{"samples":10000,"seed":622},{"samples":10,"seed":622},{"samples":1000,"seed":622},"SOURCE_0622_SEEDED_MONTE_CARLO_PI_ESTIMATE_WITH_STATISTICAL_INTERVAL"),
_case(624,{"sample":[2.1,2.4,2.8,3.0,2.7,2.5,2.9,2.6,2.3,2.8],"t_critical":2.262},{"sample":[2.0],"t_critical":12.706},{"sample":[1.0,3.0],"t_critical":12.706},"SOURCE_0624_STUDENT_T_CONFIDENCE_INTERVAL_ASSUMPTIONS_AND_DEGREES_OF_FREEDOM"),
_case(625,{"sample":[1.0,2.0,2.0,3.0,4.0,5.0,5.0,6.0,7.0,8.0],"resamples":1000,"seed":625},{"sample":[1.0,2.0],"resamples":999,"seed":625},{"sample":[1.0,2.0],"resamples":1000,"seed":1},"SOURCE_0625_ONE_THOUSAND_BOOTSTRAP_RESAMPLES_AND_FIXED_SEED"),
_case(628,{"x":[1,2,3,4,5,6,7,8],"y":[3,4,5,6,7,8,9,10]},{"x":[1,2,3],"y":[1,2]},{"x":[1,2,3,4],"y":[2,4,6,8]},"SOURCE_0628_SPURIOUS_COMMON_TREND_CORRELATION_NOT_CAUSATION"),
_case(630,{"x1":[1,2,3,4,5,6,7,8],"x2":[1.01,1.99,3.02,3.98,5.01,5.99,7.02,7.98]},{"x1":[1,2,3],"x2":[1,2]},{"x1":[1,2,3,4],"x2":[1,2,3,4]},"SOURCE_0630_REDUNDANT_PREDICTORS_MULTICOLLINEARITY_AND_VIF"),
_case(631,{"train":[[0,0],[1,1],[2,4],[3,9],[4,16],[5,25]],"validation":[[6,36],[7,49],[8,64]]},{"train":[[1,1]],"validation":[[2,4]]},{"train":[[0,0],[1,1],[2,4]],"validation":[[3,9],[4,16]]},"SOURCE_0631_HIGH_DEGREE_SMALL_SAMPLE_TRAIN_VALIDATION_OVERFIT_COMPARISON"),
_case(634,{"series":[float(i)+0.1*(i%2) for i in range(40)],"trend_threshold":0.01},{"series":[1,2,3],"trend_threshold":0.01},{"series":[1.0]*12,"trend_threshold":0.01},"SOURCE_0634_LINEAR_TREND_STATIONARITY_EVIDENCE_AND_POWER_LIMIT"),
_case(635,{"sample_rate":100.0,"frequency":5.0,"samples":1000},{"sample_rate":100.0,"frequency":5.0,"samples":16},{"sample_rate":128.0,"frequency":8.0,"samples":1024},"SOURCE_0635_DISCRETE_FOURIER_TRANSFORM_KNOWN_SINUSOID_FREQUENCY"),
_case(636,{"sample_rate":100.0,"frequency":80.0,"samples":1000},{"sample_rate":0.0,"frequency":80.0,"samples":1000},{"sample_rate":100.0,"frequency":50.0,"samples":1000},"SOURCE_0636_BELOW_NYQUIST_SAMPLING_AND_ALIAS_FREQUENCY"),
_case(637,{"sample_rate":100.0,"frequency":5.0,"high_frequency":30.0,"cutoff":10.0,"samples":1000},{"sample_rate":0.0,"frequency":5.0,"high_frequency":30.0,"cutoff":10.0,"samples":1000},{"sample_rate":100.0,"frequency":2.0,"high_frequency":10.0,"cutoff":10.0,"samples":1000},"SOURCE_0637_LOWPASS_CUTOFF_ATTENUATION_AND_PASSBAND_PRESERVATION"),
_case(640,{"lambda":20.0,"step":0.2,"steps":20},{"lambda":20.0,"step":-0.1,"steps":20},{"lambda":20.0,"step":0.05,"steps":20},"SOURCE_0640_STIFF_ODE_EXPLICIT_EULER_STABILITY_BOUNDARY"),
_case(641,{"x":1.0,"y":1.0,"z":1.0,"dt":0.01,"steps":1000},{"x":float("nan"),"y":1.0,"z":1.0,"dt":0.01,"steps":100},{"x":1.0,"y":1.0,"z":1.0,"dt":0.001,"steps":1},"SOURCE_0641_LORENZ_RK4_REPRODUCIBILITY_AND_INITIAL_CONDITION_SENSITIVITY"),
_case(642,{"initial_delta":1e-6,"steps":500},{"initial_delta":0.0,"steps":500},{"initial_delta":1e-9,"steps":100},"SOURCE_0642_PERTURBED_CHAOTIC_TRAJECTORY_DIVERGENCE_QUANTIFICATION"),
_case(643,{"quadratic":[2.0,0.0,4.0],"linear":[2.0,-8.0]},{"quadratic":[1.0,2.0,1.0],"linear":[1.0,1.0]},{"quadratic":[1.0,0.0,1.0],"linear":[-2.0,4.0]},"SOURCE_0643_POSITIVE_DEFINITE_QUADRATIC_ANALYTIC_OPTIMUM"),
_case(644,{"initial":-1.5,"iterations":200,"learning_rate":0.02},{"initial":1.0,"iterations":200,"learning_rate":-0.1},{"initial":1.5,"iterations":200,"learning_rate":0.02},"SOURCE_0644_NONCONVEX_MULTIPLE_LOCAL_MINIMA_AND_INITIALIZATION_DISCLOSURE"),
_case(645,{"x":1.25,"step":1e-5,"tolerance":1e-6},{"x":1.25,"step":0.0,"tolerance":1e-6},{"x":0.0,"step":1e-4,"tolerance":1e-5},"SOURCE_0645_ANALYTIC_VERSUS_FINITE_DIFFERENCE_GRADIENT"),
_case(646,{"x":1.25,"step":1e-5,"tolerance":1e-6,"network":[2,2,1]},{"x":1.25,"step":0.0,"tolerance":1e-6,"network":[2,2,1]},{"x":0.0,"step":1e-4,"tolerance":1e-5,"network":[2,2,1]},"SOURCE_0646_SMALL_NEURAL_NETWORK_GRADIENT_CHECKING"),
_case(647,{"masses":[10.0,0.0,5.0],"transfers":[[0,1,3.0],[2,1,2.0]]},{"masses":[1.0,0.0],"transfers":[[0,1,2.0]]},{"masses":[1.0,0.0],"transfers":[[0,1,1.0]]},"SOURCE_0647_CLOSED_SYSTEM_MASS_CONSERVATION"),
_case(648,{"steps":500,"dt":0.05},{"steps":0,"dt":0.05},{"steps":1,"dt":0.001},"SOURCE_0648_IDEAL_OSCILLATOR_ENERGY_DRIFT_AND_INTEGRATOR_BEHAVIOR"),
_case(649,{"seed":649,"samples":1000},{"seed":649,"samples":0},{"seed":1,"samples":100},"SOURCE_0649_FIXED_SEED_STOCHASTIC_SIMULATION_REPRODUCIBILITY"),
_case(650,{"raw_csv":"id,value\na,1.0\nb,2.0\nc,3.0\nd,4.0\n"},{"raw_csv":"id,value\na,1.0\nb,not-a-number\n"},{"raw_csv":"id,value\na,0.0\nb,0.0\n"},"SOURCE_0650_RAW_DATA_TO_TRANSFORMATION_SUMMARY_FIGURE_SPEC_AND_CONCLUSION_TRACE"),
]
CONTROL_EXPECTATIONS={}
for spec in CASES:
 n=spec["case_id"][-4:]
 CONTROL_EXPECTATIONS[spec["negative_expect"]]={"rejected":True}
 CONTROL_EXPECTATIONS[spec["boundary_expect"]]={"rejected":False}
