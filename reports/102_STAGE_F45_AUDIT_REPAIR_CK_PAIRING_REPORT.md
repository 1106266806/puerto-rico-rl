# F45 audit repair and paired C/K experiment

{
  "status": "COMPLETE_PENDING_NATIVE_EXIT",
  "engineering_instruments": {
    "instrument_g1_fd1d6dd7\\instrument_result.json": {
      "C_old_U_numeric_equivalence": "PASS",
      "at": 1792358987.8561997,
      "audit": {
        "scope": "ENGINEERING_SYNTHETIC_ONLY",
        "status": "PASS",
        "tolerance": 1e-12,
        "values_checked": 50
      },
      "evaluation_games": 224,
      "evaluation_shards": 56,
      "instrument_training_samples": 24576,
      "instrument_updates": 12,
      "legacy_reference_samples": 2048,
      "legacy_reference_updates": 1,
      "production_games": 0,
      "production_samples": 0,
      "real_shard_rejections": [
        "missing",
        "duplicate",
        "identity"
      ],
      "recorded_replay_games": 224,
      "recovery_validation_samples": 8192,
      "recovery_validation_updates": 4,
      "restore_trials": [
        "s0C",
        "s0K"
      ],
      "run_kind": "INSTRUMENT",
      "shadow_comparisons": 116,
      "source_hash": "D55181ED3B8BDA3AD3F1A18EA4A645408AEE505BDEA0BDBFB9C6C227E0119FA1",
      "status": "PASS"
    },
    "instrument_g5_44688e17\\instrument_result.json": {
      "C_old_U_numeric_equivalence": "PASS",
      "at": 1792397349.8377292,
      "audit": {
        "scope": "ENGINEERING_SYNTHETIC_ONLY",
        "status": "PASS",
        "tolerance": 1e-12,
        "values_checked": 50
      },
      "evaluation_games": 224,
      "evaluation_shards": 56,
      "instrument_training_samples": 24576,
      "instrument_updates": 12,
      "legacy_reference_samples": 2048,
      "legacy_reference_updates": 1,
      "production_games": 0,
      "production_samples": 0,
      "real_shard_rejections": [
        "missing",
        "duplicate",
        "identity"
      ],
      "recorded_replay_games": 224,
      "recovery_validation_samples": 8192,
      "recovery_validation_updates": 4,
      "restore_trials": [
        "s0C",
        "s0K"
      ],
      "run_kind": "INSTRUMENT",
      "shadow_comparisons": 118,
      "source_hash": "D55181ED3B8BDA3AD3F1A18EA4A645408AEE505BDEA0BDBFB9C6C227E0119FA1",
      "status": "PASS"
    },
    "instrument_targeted_488045ad\\instrument_result.json": {
      "C_old_U_numeric_equivalence": "PASS",
      "at": 1792352515.5341086,
      "audit": {
        "scope": "ENGINEERING_SYNTHETIC_ONLY",
        "status": "PASS",
        "tolerance": 1e-12,
        "values_checked": 50
      },
      "evaluation_games": 224,
      "evaluation_shards": 56,
      "instrument_training_samples": 24576,
      "instrument_updates": 12,
      "legacy_reference_samples": 2048,
      "legacy_reference_updates": 1,
      "production_games": 0,
      "production_samples": 0,
      "real_shard_rejections": [
        "missing",
        "duplicate",
        "identity"
      ],
      "recorded_replay_games": 224,
      "recovery_validation_samples": 8192,
      "recovery_validation_updates": 4,
      "restore_trials": [
        "s0C",
        "s0K"
      ],
      "run_kind": "INSTRUMENT",
      "shadow_comparisons": 110,
      "source_hash": "4F32141CB12630883EE671CA702B475B49EA9ABE4F5327FAD5B80D389B172FE0",
      "status": "PASS"
    },
    "adapter_g1_1792358988756112300\\adapter_result.json": {
      "adapter_updates": 12,
      "evaluation_adapter": {
        "games": 224,
        "same_actions_terminal_RNG": true,
        "status": "PASS",
        "tasks": 56
      },
      "legacy_root": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\engineering_validation\\stage_f45_audit_repair_and_ck_pairing\\instrument_g1_fd1d6dd7",
      "model_Adam_RNG_active_game_exact": true,
      "recovery_updates": 4,
      "root": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\engineering_validation\\stage_f45_audit_repair_and_ck_pairing\\adapter_g1_1792358988756112300",
      "source_sha256": "465BF8F3F69C9966C41D2FF33D5CD738FB64B38575B45E524CA10E347F5A7487",
      "status": "PASS",
      "teacher_frozen": true,
      "wall_seconds": 696.5250542163849
    },
    "adapter_g5_1792397350951540000\\adapter_result.json": {
      "adapter_updates": 12,
      "evaluation_adapter": {
        "games": 224,
        "same_actions_terminal_RNG": true,
        "status": "PASS",
        "tasks": 56
      },
      "legacy_root": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\engineering_validation\\stage_f45_audit_repair_and_ck_pairing\\instrument_g5_44688e17",
      "model_Adam_RNG_active_game_exact": true,
      "recovery_updates": 4,
      "root": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\engineering_validation\\stage_f45_audit_repair_and_ck_pairing\\adapter_g5_1792397350951540000",
      "source_sha256": "465BF8F3F69C9966C41D2FF33D5CD738FB64B38575B45E524CA10E347F5A7487",
      "status": "PASS",
      "teacher_frozen": true,
      "wall_seconds": 817.1317338943481
    },
    "adapter_targeted_1792352516970482800\\adapter_result.json": {
      "adapter_updates": 12,
      "evaluation_adapter": {
        "games": 224,
        "same_actions_terminal_RNG": true,
        "status": "PASS",
        "tasks": 56
      },
      "legacy_root": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\engineering_validation\\stage_f45_audit_repair_and_ck_pairing\\instrument_targeted_488045ad",
      "model_Adam_RNG_active_game_exact": true,
      "recovery_updates": 4,
      "root": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\engineering_validation\\stage_f45_audit_repair_and_ck_pairing\\adapter_targeted_1792352516970482800",
      "source_sha256": "FDA881BCBD3E0065B54B3F1E59BD104BFF4BE79B21A0103CD908BCC5B13EE891",
      "status": "PASS",
      "teacher_frozen": true,
      "wall_seconds": 739.2150113582611
    }
  },
  "evaluation_inference_calls": {
    "cal": 862492,
    "dev": 9040987
  },
  "shadow_inference": {
    "analysis_index": [
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\M13_EXPERT_TRIPLE\\seed_0000\\f45_trace_analysis.json",
        "sha256": "63308BA23BCEADAD9B2D1B67F355E979C2E5A595E7B9556435449C1774EED830",
        "shard_sha256": "3CA51597DEF6188B5A81FE531F9651BAC9736BBAA1B9D65F685A6FA2D68F7784"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\M13_EXPERT_TRIPLE\\seed_0000\\f45_trace_analysis.json",
        "sha256": "04EDE77BC931B824D0ADDE1FF3B72B711657D19098194B851422FDEB482F0276",
        "shard_sha256": "168EB0AE7086A26B2839EB179622B89ABF9D838A0083AD29DFA93AF968851608"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\M13_EXPERT_TRIPLE\\seed_0000\\f45_trace_analysis.json",
        "sha256": "3C06CB1CB666B31B085248A0D7392CA74FE5DB2A2690F31DC5BA5E0FD9905A05",
        "shard_sha256": "CF2E7A898FC85753F7FED3615F5B1A8E9E0EC016669C3D888EE28EC50E8B75F3"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\M13_EXPERT_TRIPLE\\seed_0000\\f45_trace_analysis.json",
        "sha256": "648D13099C8226FA4E6EAD6B7A9661F83CD8B6ED4CAF0FBCE1E1BD57457CBE24",
        "shard_sha256": "17735A96B865318988600F98B61C7FD7B1B93764C257837036D4D4EAFD809BC5"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\M13_EXPERT_TRIPLE\\seed_0000\\f45_trace_analysis.json",
        "sha256": "E2CEE572BAF30F6CD10ED1E33D409AEB3B0D802090634A58180EE97E16444D11",
        "shard_sha256": "B365DE7BCFFCF1769B01E2CEE12D806BB428C088E2096B123CBD2DCA92500C81"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\M13_EXPERT_TRIPLE\\seed_0000\\f45_trace_analysis.json",
        "sha256": "1D5CF04C96F5A276823866EAA00316311970168054DE6ACF280EB66A75FBA399",
        "shard_sha256": "6DDD1542CA742FBEC4501324154F53A32B8418D5A849422DD5F677E4D23E44DB"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\M13_EXPERT_TRIPLE\\seed_0000\\f45_trace_analysis.json",
        "sha256": "24E79B53B7D33135B4B766D11FC07D8A6222F876C3794906855885087418470C",
        "shard_sha256": "FC3321282170BB5B605DEF9E0FFBA657A08CCAD6A7751B9A18B6BE70F0B44D46"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\M13_EXPERT_TRIPLE\\seed_0000\\f45_trace_analysis.json",
        "sha256": "5B6C0A6B5021452E9C1BB551FED59999508DFEC0B82478B808EB6AB177B97106",
        "shard_sha256": "F8BC907653C1B84AEF1E652951342F383059BD2A1D3571B66DFE2D13DBB162BB"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\X01\\seed_0000\\f45_trace_analysis.json",
        "sha256": "8F7916E1B1960A4A95052AECDC7E1D5B06E93B6D45A64CF609225E1826F27130",
        "shard_sha256": "963D63F3863A470B0A912201A35E9E3F31438406768E45FF226C08DD2350DDAA"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\X01\\seed_0000\\f45_trace_analysis.json",
        "sha256": "2A3481D3FC93F6542603E97A594555AEB070C40698E59399E5AFE8E0262CBC8A",
        "shard_sha256": "E00F3A7C9980B4164C6B40CBFA425246F77CC804B614A0266C043E7966626A4C"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\X01\\seed_0000\\f45_trace_analysis.json",
        "sha256": "E64ABDA8181D997F2D51EC4A34F4C5E6F4CB5D5CEAD762A969117F95EA4B9849",
        "shard_sha256": "61A4D7979FBC04D602DED8AE76B62CC540AAD5F3A6F7C2CD1FBCF35B3FFDBE62"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\X01\\seed_0000\\f45_trace_analysis.json",
        "sha256": "ED63DF122042B78011DF0DAAB59F8E1D6BAEA7AF1BA76F4B72E8FD4EDF79EB1B",
        "shard_sha256": "FCE1CE641C70D3CAAF06AA5815C811CF38E8772454A99D615FB8DAB563E499B9"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\X01\\seed_0000\\f45_trace_analysis.json",
        "sha256": "9E89C889E516B27F6A8FE9CA0B0FEDFFDFAD9CFBB69AB141C311E58FED6E62A9",
        "shard_sha256": "DCE7FB3FF9D1492D8F9D1F12E329C999B49AC6454D44D5589FC68DD4DC6D84A8"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\X01\\seed_0000\\f45_trace_analysis.json",
        "sha256": "5349FB8E4232A3FD899F9B2C4DE2F19FF9776E4CCBF9AD788524F8C1AE2D5ECF",
        "shard_sha256": "AF3B3B076B09A22102FF2661DA1B44B735F97FD31345AFD1F244C5C8BD7B45C8"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\X01\\seed_0000\\f45_trace_analysis.json",
        "sha256": "40C11FAC9DB7FB6C2D6975060A91120624A4958C5B607AF1A778E34A72C5A697",
        "shard_sha256": "3BD37B19B6EA768E3CB19CC08EF3FD8E996684074679900B17D0FF72ADD89CA3"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\X01\\seed_0000\\f45_trace_analysis.json",
        "sha256": "FDEA35F9D2EF9A5910B9D6248569E318309DA08C9F45229F50607DD751FB842B",
        "shard_sha256": "04F55AFCEF4C0B3251799A9202789BF53A4BAB4C22F558A66EFEDAD195FAA14C"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\X02\\seed_0000\\f45_trace_analysis.json",
        "sha256": "B79A6E7ED2C3D2AAB6AF47611B880FA364F43FD97ADFB6A731DE94BE4D1050CF",
        "shard_sha256": "5B4675536C4D89864D32E8B325EC6951CFC87A55DF6EBD25D852E64D277B2A2A"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\X02\\seed_0000\\f45_trace_analysis.json",
        "sha256": "A7B5761B754E649BCF8D3D6AD714A0BD63AF87FBDD6B746ACD8336D9C384B11D",
        "shard_sha256": "3C9824A71010D9782B784A7C61860618200C6FF0B423ED7C9D1E010C1FD76048"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\X02\\seed_0000\\f45_trace_analysis.json",
        "sha256": "61CB081DA6B4D1111230C0627FD76658BF8C48CEC6886C0937C0E54671E5D5E0",
        "shard_sha256": "A3E031ACE01F0D1304BEA1EB8E5FB0176E9E88238A856B51302BB60AA2E513DE"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\X02\\seed_0000\\f45_trace_analysis.json",
        "sha256": "E0C36173250EA29C70232661D580EF19738BABCB95C852BC4399D9D8317F616E",
        "shard_sha256": "5EC561C774FB0AE58F2C2E135C577A808D7DA5089341990F24873E2503FD806E"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\X02\\seed_0000\\f45_trace_analysis.json",
        "sha256": "085D57F37392B1EF995950C8B1DDBD42962DE98F66E4BDD516168C23C33C3D17",
        "shard_sha256": "7497436CF82AD0DBF2DF8F1F4A9F401FF89A11D03F1953A4060BC199075C6675"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\X02\\seed_0000\\f45_trace_analysis.json",
        "sha256": "3D036A2EEF782BA44F5A9A6748254DB6F525609B621008976C628D9505AEC720",
        "shard_sha256": "90E409D68FBA4478C594BFCF51D374AF1B4B450553A71AC8E4A8F878F9322CEC"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\X02\\seed_0000\\f45_trace_analysis.json",
        "sha256": "EC2C04D57ED225D909757E1F86DF392E77524369F636883E62C3B96432A2CD35",
        "shard_sha256": "FCCD59D794D34D1E23CE6E02E6783362CC6E60B6F7984A797A5BFA0D65150310"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\X02\\seed_0000\\f45_trace_analysis.json",
        "sha256": "1AB3592DE336ED7A971F18C6C2CDE27FE284370415202F187EFD6DF3F32FA8F7",
        "shard_sha256": "84959920BCB0BE41428CC2A13273D5E4D94292FF87F73C219C70CFDC732349D8"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\D01\\seed_0000\\f45_trace_analysis.json",
        "sha256": "E1AF7E0589C8AC318A380D98FE278CC58BE3AD1D568CE8938B3C5FA356CBA704",
        "shard_sha256": "E32B5F4FD845D6DD8982B08F1AC589AF2D3AAB548492E114436DE28FCB1F10A9"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\D01\\seed_0000\\f45_trace_analysis.json",
        "sha256": "5982B30B7A8BC8FAAB41400CEE3F58EC20379067D5C45308943C2C9306367725",
        "shard_sha256": "41672ABAD6302D3273B7E5586BC20B52A4578BA72E5777720677B54B63FA03EB"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\D01\\seed_0000\\f45_trace_analysis.json",
        "sha256": "C721B3E71BB142895415B0C46AB703B49EA3449099DB82CF7C621352B969DADF",
        "shard_sha256": "4FB99BA2457852AD4267B859E71090933F7CEEED5DE48D1497E17D96D4DBB314"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\D01\\seed_0000\\f45_trace_analysis.json",
        "sha256": "15E706C89D298AFC9C442ADC79AEC87081FBC0A1065BD701A9F39C18DF245A29",
        "shard_sha256": "032A6A0CA3BCDAA2B48881068241602CF4B04AD65663AC106DA3DA2642C102FE"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\D01\\seed_0000\\f45_trace_analysis.json",
        "sha256": "321D48EBF8683787838B33AC96121C110C2CF9E207432801E5A88D66EFF389F5",
        "shard_sha256": "32296D2943EF1E811FA4A68D4C49885EB5C229A6C75C328D939012D19CE6A1B1"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\D01\\seed_0000\\f45_trace_analysis.json",
        "sha256": "6EF0307480D149C22CEEF98B3136479183D1CECD97D58CE825DE43F2CB931B8E",
        "shard_sha256": "94C272358E136BDA9BBA8E3E6316F19D3E8FAE45DAAC81B9D43606E3B0BB8DB1"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\D01\\seed_0000\\f45_trace_analysis.json",
        "sha256": "EEFCB30183FAE63999A96A80A414DBF231EA05BCA74D18A2A57403F403C87303",
        "shard_sha256": "ACBFF244ECF6766DC6DDE271CEA3B9CEA0A821D558FE8313B3EF8F3569362F4C"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\D01\\seed_0000\\f45_trace_analysis.json",
        "sha256": "2C3FD4E8B323C2F0C9BF0F5885DED9E09731EE0866085794F8B774B179E8BA16",
        "shard_sha256": "52866429486099CAD60D15E02567995699C09B31605B751C4AE250C2805AB5C7"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\M13_EXPERT_TRIPLE\\seed_0001\\f45_trace_analysis.json",
        "sha256": "73EDC8C7AEEECCF40E777EBBA48FCF708A287CF01CB1AE04D7CCF5E60AE3C47C",
        "shard_sha256": "260513316D4B8D5F7F185B561C687558B4BA9ECB04849D6689153C1ACA5F77F7"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\M13_EXPERT_TRIPLE\\seed_0001\\f45_trace_analysis.json",
        "sha256": "6AFBDB09F18CD4E879765853B6622C6B39F8086276B04E29AF939A690D3C56FC",
        "shard_sha256": "C62C9CEC19ED135C16C3350BB05215F0E2D36B28B9F5D0B6151A1FA15D46E883"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\M13_EXPERT_TRIPLE\\seed_0001\\f45_trace_analysis.json",
        "sha256": "CCBD29C801C266FE063912A6E01A2489E6FDC8EA2EBD2B180E305A74F77D32E0",
        "shard_sha256": "D7332EBC39252630E30EFAB05884E8E1B61225DB9836E68E956ED521CF691666"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\M13_EXPERT_TRIPLE\\seed_0001\\f45_trace_analysis.json",
        "sha256": "37428B6D7D6EE77D77096BA68B8ACB8574899FE09FA93BF87511A15297BB8013",
        "shard_sha256": "79DC3BC21E40BAFBC060814EF426C1EF51423F87D87660C791BACEDA6E5F7BAB"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\M13_EXPERT_TRIPLE\\seed_0001\\f45_trace_analysis.json",
        "sha256": "982D1EAB14EDFEC244F3AB2EA01F6A5BCFA446342C2B88F32A3BD8DA5BA224CB",
        "shard_sha256": "6E66C1870695C485316EA1D6039C94AFEFDDDC623A38E886B3935413B7AF34E3"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\M13_EXPERT_TRIPLE\\seed_0001\\f45_trace_analysis.json",
        "sha256": "8CF79162CE9A4CFB4C2BC962C6E3F4CBDE49EE28980BEB374046CB1B6813F10B",
        "shard_sha256": "4B742D1181BEDFEE225D85C109F59631F9CF75D7AACD43408123D531E6565AB9"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\M13_EXPERT_TRIPLE\\seed_0001\\f45_trace_analysis.json",
        "sha256": "4A1733216B7DE133893BAB31D129BBD4E3450A5592B3C8AB3642B58E595ED5B3",
        "shard_sha256": "5DAABD248C4A3C5FACCE3D1E8D932AF79775B54E55417F282EC1F71DA8D68DBE"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\M13_EXPERT_TRIPLE\\seed_0001\\f45_trace_analysis.json",
        "sha256": "6CFACE81386060C5A1A1D31D81767F093896457AFCE313DEDFD50AD25F404162",
        "shard_sha256": "4B22899A7034B88B147C580A93DE94E7F9D2743C251078E370D588A0BF66D356"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\X01\\seed_0001\\f45_trace_analysis.json",
        "sha256": "DF567256F62AF71E9189FAC1BFEE3A4DDCA356A04BB480003998CB015D459E77",
        "shard_sha256": "E187526C3AE3664B61639BA4FB9B824C37A9FB5B409B1CD491225A1DE2E63408"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\X01\\seed_0001\\f45_trace_analysis.json",
        "sha256": "696D0CA10780393979E82964CEC093798640A5A9D17F06FE73260A3A24E770B1",
        "shard_sha256": "51166EAEA9CFC80925219E8A03D836310F3344B9103EC17D1B84C9021AE2F285"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\X01\\seed_0001\\f45_trace_analysis.json",
        "sha256": "2EFB73DF908C3CB044B1B605D5F14A4113800E0CD856B3D272B2ABCBB980D6B8",
        "shard_sha256": "E109DA2EB40FD53E89911588B891CF21D32BD81F6431C2A1029CF700B13D1C6A"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\X01\\seed_0001\\f45_trace_analysis.json",
        "sha256": "8084F0B33DE0C56281AF729DC83F751FABEF14163DE8761333B2ACA198A60F4A",
        "shard_sha256": "88AE992A275336430880D42ECAD41C8B1FB8E23E9BCDCAADA65E0D95096444F0"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\X01\\seed_0001\\f45_trace_analysis.json",
        "sha256": "9372CBE43034D4DAE490810B17B740435BE268F3EE513EF5D5E0C0EE2D35E340",
        "shard_sha256": "7A609D800A2F739FB9D7599A9E36217D4E226877AB46E36B843C0945063373CB"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\X01\\seed_0001\\f45_trace_analysis.json",
        "sha256": "AE3C3108A67712487B4A1D8C6DE918C0ACF1BCA2FB50EE8D8B6E899892B6C062",
        "shard_sha256": "ABA95D86E0C7D4C57305621E0AB9A9DD1E65468E6426757D615C97178F046C08"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\X01\\seed_0001\\f45_trace_analysis.json",
        "sha256": "D1F8CBFA7DD2B312B4AC6BEF633BC8D895CAD6B4BE257F9BA5777A2E3210E587",
        "shard_sha256": "47C7ABA0B0CB503150875FFA80BBFD420B4BED1E2DE5806327841B306365E772"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\X01\\seed_0001\\f45_trace_analysis.json",
        "sha256": "E1F29C7A02AAE6CCA390FBD5E3C8C287AB37C948894D7D4BFA773E2A0D4AF18A",
        "shard_sha256": "10D7643CD50469D444B94AF1CFD46131FB8DC91CD84DB9286D98CE21430B0918"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\X02\\seed_0001\\f45_trace_analysis.json",
        "sha256": "F72F6359A89A21FC05EC69B97976DB7B16DD770A75F223DEFD5692CD55E2CD69",
        "shard_sha256": "33F79A17ACF828B13D0B2E9624090FADB720BB073756A67DAEAEF4D26A06BAE0"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\X02\\seed_0001\\f45_trace_analysis.json",
        "sha256": "37E4EB80FC72F2E945EC714E7F4289166D7CEBA132609A4DE4B9D59D2C8A3E50",
        "shard_sha256": "5BBD95AEC7B67217A536F5516A232D40D534D95A1A75E84CA1DB0FC18D16DE02"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\X02\\seed_0001\\f45_trace_analysis.json",
        "sha256": "46A0420A7C0B321F5CF2DF44459264FF7E8073889C3E806279BCD8DC0F0E79CD",
        "shard_sha256": "9E0F053077C5F9B3F0ECA6F0B43397AB9579629ACF56B0A40071152B95794B34"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\X02\\seed_0001\\f45_trace_analysis.json",
        "sha256": "A315BF44DA15E46532653EFD9DE2AE8646344EDCDA23DB3CCBCA2AFA63B5887D",
        "shard_sha256": "C9F0A6D613B488A8362F20D136C3676CA73F8AFFEDAB1E9E196E03C46463FC6A"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\X02\\seed_0001\\f45_trace_analysis.json",
        "sha256": "6B61F46B349A2B987E1C2DB5F126B3BB2156C8962D81696CB0FCB9C4578315C6",
        "shard_sha256": "3A1C63B5CE59ED840DBEC94EA690D3B063EFE8A7AF5A6CDCABD581B18741E462"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\X02\\seed_0001\\f45_trace_analysis.json",
        "sha256": "75FFCD051D77705C70CC3E57E48EDA78D139D749D0912DF331DF11E809CB5BCE",
        "shard_sha256": "E3BFC4A66090C9043B7062B6AAFC213D48B6B47CAC0DC07E405392979D740DA4"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\X02\\seed_0001\\f45_trace_analysis.json",
        "sha256": "C5E802B2B9860B67E168663AEFD506B85C1F04D649C4B126CC5B35BB3BCCA67C",
        "shard_sha256": "0A41243D4C30526FEC9E3D215937FA90DC0779C71AD0A38EB8B31BF11469001D"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\X02\\seed_0001\\f45_trace_analysis.json",
        "sha256": "5F81EDAEBFF8BDD13ED130C476A6823A12EB2EEF373D47814A2309DB11CB7EB4",
        "shard_sha256": "E920FA377652A9D43BBCFA48ED809AD9F5830226C1F5A249BAB374D9F7B2451C"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\D01\\seed_0001\\f45_trace_analysis.json",
        "sha256": "15DF5A1CA443E873BC2730764DFE1D5EDDAE8F6581F9CFEED29F4A9540DEBCFB",
        "shard_sha256": "CC98770DC02E4F655E50BA10309FE48AD596A2FB8BB4473DAC739506452D9112"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\D01\\seed_0001\\f45_trace_analysis.json",
        "sha256": "244F83840ECFA8C393334FFC8ECAA45631E8CD9A24320CFE11BC7E4CA634FEEA",
        "shard_sha256": "5E5A80E61B3D323B795497FD9B87102127BBC0B965B95D58F8DF3E2F678452FA"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\D01\\seed_0001\\f45_trace_analysis.json",
        "sha256": "37DD6AB048C52820E1D1D8059BD67716C7CA6204105C6C211690D4445BA9EB18",
        "shard_sha256": "FDB7AB8993961B7796310400C465CDA26AB90337E720272CDAE02C70926DD239"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\D01\\seed_0001\\f45_trace_analysis.json",
        "sha256": "675C902D037763100CC551AEB071B84762803B869ABC10683218BFB926C5BFA7",
        "shard_sha256": "7538A363226106E2902DD3F745D2C2AEFEB001526227103A0C2EFB3D36F152B4"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\D01\\seed_0001\\f45_trace_analysis.json",
        "sha256": "1169E9ED1CBD9E30D0E13A2C0E24DA57018BEC3F785C42835C907DCE15D72677",
        "shard_sha256": "09E5A271D3C2FE6F6EA34A69FB3AD5555AA23428649557E4CF8D7C222BA6FE2C"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\D01\\seed_0001\\f45_trace_analysis.json",
        "sha256": "FD9A25F9A1CA3EE7660E2665980C5CA20E389A5EF663E212C4B5D6A1510AB7AD",
        "shard_sha256": "B31AB837BCEAC97805C8BF1836A70CE7E0D91491A20AB2AF346C5C9C703A8664"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\D01\\seed_0001\\f45_trace_analysis.json",
        "sha256": "2537134040CE44D80CD3E486B30C0385727878E4EA36D3B8340A01BA847325C1",
        "shard_sha256": "1EEBF2C2A2CE4A1632AA99BAED93C2B7ABF8E7F190B6303DC9D2688EE1F8AB79"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\D01\\seed_0001\\f45_trace_analysis.json",
        "sha256": "6EBAD46F43916021BC27E2A7A8211D2D86D3831627F3F66DF5ADFF3FB326D82E",
        "shard_sha256": "5D328B6E2F843D8474FE0689849FEE5A143B0DB6502C9E4DA6BE158DD9A4676D"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\M13_EXPERT_TRIPLE\\seed_0002\\f45_trace_analysis.json",
        "sha256": "9B53B3D66BA76C84516AD87726AC2D8ECE8BD87011ED7B9118B8D3FA776A8D62",
        "shard_sha256": "71DC266953E04274E7DBFA4E324B291CDBAF1FB1F152FE41A2C52139252B61D9"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\M13_EXPERT_TRIPLE\\seed_0002\\f45_trace_analysis.json",
        "sha256": "7871B9DA1C13D45F7311FB2095165ACE39987FE74ED2C41045518F77FA877551",
        "shard_sha256": "59345578F75F7B472B41E38F5962BB23F73E85A6B577ED6B541B9F18351E61D7"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\M13_EXPERT_TRIPLE\\seed_0002\\f45_trace_analysis.json",
        "sha256": "2A82CD4C21851910603D444D49A532EF10CF8FD7E0BD867744FA92A0F49D968E",
        "shard_sha256": "741CE116EF901BD3F9065B8C4201BBC04F5124485A4AB6A2CFE5702CCF79D37C"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\M13_EXPERT_TRIPLE\\seed_0002\\f45_trace_analysis.json",
        "sha256": "23E56823F2380AA148593E484C3820E2CEDAED63CE7EFBE55C2EE5205BC49328",
        "shard_sha256": "0B8D0BDA867C53162F1DC1776B8376607624AFE6EF651BB5D96A4C457A5B8279"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\M13_EXPERT_TRIPLE\\seed_0002\\f45_trace_analysis.json",
        "sha256": "4843BA5D4F9DBD0A0210909CF0C3599A05D308F4A7113F8CB1E01D6BAD1BFDCF",
        "shard_sha256": "F56E24D8C0D0C830FC7F535BC4536980E250AB93ED427802123BC8F6187A2AEB"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\M13_EXPERT_TRIPLE\\seed_0002\\f45_trace_analysis.json",
        "sha256": "8EEC4631CEA215C15B7EF1BCC42020C3928F6368EF5989BAEE2A88EDA3C0ABB8",
        "shard_sha256": "2CDAB0E3FBE3DEB2F3D2576390A43CDE11D284162FA379E80CDA317F4D32492B"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\M13_EXPERT_TRIPLE\\seed_0002\\f45_trace_analysis.json",
        "sha256": "8F411AB235CD095DF3926279F3FDA6607DF4523E21D4AF72BF5AB258AFD8E1F8",
        "shard_sha256": "557B462531E439240B8A25A2B30292D25677B09C84062877397F60AE269C6043"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\M13_EXPERT_TRIPLE\\seed_0002\\f45_trace_analysis.json",
        "sha256": "A5F295E751928226DEEF04DDCB29400983D80AF73A7EB5E8A04DB9F78A513822",
        "shard_sha256": "5B2D6CCA474796170DA97BD547CF02D1369EE68D19417AE73FDD342096C7841D"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\X01\\seed_0002\\f45_trace_analysis.json",
        "sha256": "8527117E5AE724D785F867048DECC750F440A39DDAB156C9B89B22D835A73033",
        "shard_sha256": "0F5250021197736756BB6D89138AA018016CB947855AC88C294BCCE0D3C81A13"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\X01\\seed_0002\\f45_trace_analysis.json",
        "sha256": "93FAC63EF982A4B90A58E9756BC797AB0CBB89379AB9B7ACB6A4AD7BCCD6AFE8",
        "shard_sha256": "3CFF585DE5B3C014F7D556AB9501BC3CA2B082A7232E9C44BCA450274D58D927"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\X01\\seed_0002\\f45_trace_analysis.json",
        "sha256": "2A9BA2632427654290A4A827C39F517A8508416322A086528748190FDBD38F15",
        "shard_sha256": "9913133124159462D295BA56E48E63C52F60CB7F85336B49BCFFBC4A4FB0F95C"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\X01\\seed_0002\\f45_trace_analysis.json",
        "sha256": "6DE97C644DA6AE04080A2ACE51CD2B59468DD0DED8B7B26593D57E5C983314FF",
        "shard_sha256": "B419DB8B44F613126DF69E8CE65AFDD68E887F15509F4C5503D9FA2DA0406000"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\X01\\seed_0002\\f45_trace_analysis.json",
        "sha256": "33580FA13F3BD414B3262F3803F6B129D32738B25FEB9904680E0A6E6A8690D3",
        "shard_sha256": "AC9E243534A4426D9153EC74EEB100B79C850ECDE90DEDF4A478624F43D88875"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\X01\\seed_0002\\f45_trace_analysis.json",
        "sha256": "48A0D8999E16840CC0175389926641A8F0377BAEB7F743D76FBB5E4EBEC5CBBB",
        "shard_sha256": "79553B52E982DEEA543256D704E872DF8A772ED014CE8123E7E1561265B5EA9C"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\X01\\seed_0002\\f45_trace_analysis.json",
        "sha256": "B5397CB2EB9D5C6D374C45D4C3639C0A1DD9EF8199978BF53D1AF09DFC8DE26D",
        "shard_sha256": "54DD5D02DC259D6882743BBBEEAB8FD55B7B7C15EB33761E9DD6B87FED7A0045"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\X01\\seed_0002\\f45_trace_analysis.json",
        "sha256": "2DDBDBCA8463E249A84F41FCCED9025AD217411F5501788914F5F7261C120233",
        "shard_sha256": "2F54C4F3C2C3532D2D0598BEAD15D74AE2BD9B9EB4A3A85E3C2281A2D941C35D"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\X02\\seed_0002\\f45_trace_analysis.json",
        "sha256": "30F9AFEB7CB6054284F8CE5B7766A5FDA619B9A40B32E672F4CBC7CA2E8E7182",
        "shard_sha256": "6F7ECB76DA6ACDB38B2409A180D224EC65EFCB7CAC577DAB144D93EC000A3CA7"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\X02\\seed_0002\\f45_trace_analysis.json",
        "sha256": "0F19E32EC009B558428C81A58C391BF28ADAA676172BB986DDE0EA4E90616B2D",
        "shard_sha256": "75B30C76A7861CE528D4DB7E336343DA39CCC7BF7B041678D8596ACF553CE6E7"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\X02\\seed_0002\\f45_trace_analysis.json",
        "sha256": "69029E488D2BE2B4BD4CCA2CE5E3F533317ECDACC9A9AD8AA1701B330EE5FB3E",
        "shard_sha256": "E42B0766403D81F028D4F552BFD82A118DEB3CB6D4AD6D1CA53A5C0A56BD9813"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\X02\\seed_0002\\f45_trace_analysis.json",
        "sha256": "5574D7150ED462C47409C5C971F421793D555FA855F65D5C1EF2F60B0363AA01",
        "shard_sha256": "889DA21CD186413945413D21039E97DD5A6716DA152264D0C3D29B071837A0C9"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\X02\\seed_0002\\f45_trace_analysis.json",
        "sha256": "678A83721998E45032A3A2D00B54A4C81B7F128BEFCA96553542D5B73936D976",
        "shard_sha256": "D6A9986A88659E0BCE71055493218BDEFCCB77F0363ADA9EE020B1F0A4B2F9D5"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\X02\\seed_0002\\f45_trace_analysis.json",
        "sha256": "D3086163EFC9D656BAEBDD046DD0C1292AE89E2CB9289BFEA86C573C6C024C19",
        "shard_sha256": "E31E6980F2DF67542A80AC891DCF331B5A410028596EC9A1C9CBECBE271E5B30"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\X02\\seed_0002\\f45_trace_analysis.json",
        "sha256": "076899CC2A5507DFD54DAC4F4B7CBBAB76E616F71C9E91B03C9AE01B04668545",
        "shard_sha256": "2D210B1F9D6BCC741BB3C440CB622032389152BA9B538A79782D2CADA1401FDF"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\X02\\seed_0002\\f45_trace_analysis.json",
        "sha256": "1398BA98CB0390D30F6869DDA920A9D7CB6EB12D33A51577E52BC6945A608767",
        "shard_sha256": "A2FC8AD9C68127D4E882E536622791CF2EE520587F7600ED5A00AF0492F0B66B"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\D01\\seed_0002\\f45_trace_analysis.json",
        "sha256": "48BA64AB33E9EB1286CAB2ABBAD1120F7D894055811FF6A1AD5692ABE44D448D",
        "shard_sha256": "67E7A3AA72117F2BCD31EB53E60D44A9C2B8C0843FF20099DAC89F3F3279C909"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\D01\\seed_0002\\f45_trace_analysis.json",
        "sha256": "255EA50922A2A93D81512ADF630CED7E44C6E77B972A473626FF5FAECD8FF7BE",
        "shard_sha256": "8F1E51C9EFA1858C1ABA0B110A83024CD6DBF6B3743BEF0A7E438551AF9920CE"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\D01\\seed_0002\\f45_trace_analysis.json",
        "sha256": "F77C3A079F2D20FDA9C1E385AE8EC29D4B816313C73E637D21F937CB87EFFAAB",
        "shard_sha256": "B586336310540F384AD8F283F2C4D5B6EC3202F36A410643527E0FD25B0F06D6"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\D01\\seed_0002\\f45_trace_analysis.json",
        "sha256": "FCF2B3660F9CC97E53DBDB709CBEEC0EB116D2DDBD199BCDEC716AC4B4E15B33",
        "shard_sha256": "B0AAB8C2E0F23DBA649A4B1E350CD95637D8330702B2AFA7BFF8C75534545E3B"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\D01\\seed_0002\\f45_trace_analysis.json",
        "sha256": "1ACE54F77152DF55468BEE26ED09BE7E0273FB31452E0BCE7773F825E7F52B91",
        "shard_sha256": "2A18FF643FBDE02EB1B5DE43F6B969580B435609A33A147B485E2B75081FB813"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\D01\\seed_0002\\f45_trace_analysis.json",
        "sha256": "35FDC79B5A462119E36D781347EAB3972EF0054C6AABDB2A5D416DBEFC0847FB",
        "shard_sha256": "3492A08B42231E723B962DBA9924A23CE3B54CAC4A5BF860BAB5E74C7CC6A3EB"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\D01\\seed_0002\\f45_trace_analysis.json",
        "sha256": "53178F0FFBE0500CC2B0E5F9900EF16677E6D6EA8FD6107BEB30F512AA43D544",
        "shard_sha256": "228480641FF9BD3BE04C2B79E56EBC6404F3DCCBAD7252AD62161FAB9DD8820D"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\D01\\seed_0002\\f45_trace_analysis.json",
        "sha256": "B647D12E8241A592D6B73254C0E58D0D147018CD37D46AA6800E0CC957360029",
        "shard_sha256": "9B4B39EB77C532E5C25E7F4CA9A19AC13542F78F21F1DFF75E1235E70F5F72BA"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\M13_EXPERT_TRIPLE\\seed_0003\\f45_trace_analysis.json",
        "sha256": "5815255CF6F686C859F1F71962B034E9E9DA99575C2C3E80BDBE29E57328BC6D",
        "shard_sha256": "D555E309FDC9C887519C12034B5FF4261B7772816561374966F816503A8C4A83"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\M13_EXPERT_TRIPLE\\seed_0003\\f45_trace_analysis.json",
        "sha256": "61085C9BFFAD50B6BBA1E1B6FD481F56419EC9884F414DC2E4492631A8B9C83F",
        "shard_sha256": "65A39AD7DF979D6BC117F8D1E0992B5B77AEDE538763D6B45AF6C88EF3D9316A"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\M13_EXPERT_TRIPLE\\seed_0003\\f45_trace_analysis.json",
        "sha256": "5B2EE3CC87D5C567263A921FF38A8F9CE53BDF56A121ADCD3D33F6E26EB12C54",
        "shard_sha256": "ED337E591ED46A18C6219F175643ECF40200F3B7D256D52065D291CA36C92125"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\M13_EXPERT_TRIPLE\\seed_0003\\f45_trace_analysis.json",
        "sha256": "014B9B4A4F6F7E5FD2919CB416E03F359C7ADA031B9ED25BAD3EAB5DBB0EEF19",
        "shard_sha256": "DFC89CA3C2E357F35C57CB32F26978F11F0B417E84F232C502F16D6E127641B7"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\M13_EXPERT_TRIPLE\\seed_0003\\f45_trace_analysis.json",
        "sha256": "520AB33A762D00BF411865511CE6765900D15D857C226195A3627FDDED7448CD",
        "shard_sha256": "A5E62ECDB3E0F88B851409DF422DEB1488D69B0DC4FC845EA9CEC1EB2ED0A772"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\M13_EXPERT_TRIPLE\\seed_0003\\f45_trace_analysis.json",
        "sha256": "3E482E53287CB4CB136E47B18264550F27EB9F85C2935EEC6F6E0E931AEF3607",
        "shard_sha256": "B917BAB4BB40F4546E135B4141628B8DD6E5C185C8882BDE8664F29F2BD34613"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\M13_EXPERT_TRIPLE\\seed_0003\\f45_trace_analysis.json",
        "sha256": "527A1400DA0CAA35A0A7674BCB8F7BAA5DC01A229983525F387A229D86557927",
        "shard_sha256": "6098C58CB56B37CF7BA28EACAE146174862E1A4879553C3B4465A2756193A995"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\M13_EXPERT_TRIPLE\\seed_0003\\f45_trace_analysis.json",
        "sha256": "973EBE4AA76FDC504C3BF14413C7FBE5047B797E6F937FCD1396F01DAA883D04",
        "shard_sha256": "2EC65867A1BDBFC8613AD045BBC519EBEC92C278EA75F8563D4AD4DEBD6E7DF0"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\X01\\seed_0003\\f45_trace_analysis.json",
        "sha256": "67734101B7C6FD8E553594F69D184D0FAF8AA69DAB7D505D82A6E2B9BCAAE146",
        "shard_sha256": "CF0F64317D06760374F0FBCE1FFA223272EDACFAB2A9110F72AF9789B0F999DB"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\X01\\seed_0003\\f45_trace_analysis.json",
        "sha256": "D0D8E3A10AE4B0C712C272312417D645B05C21F3AF43E7AB8712E96773CB9672",
        "shard_sha256": "4B04574D2F5B5A0D6219995DCB52990AA625C82D10E435429EEC28B3CB2FA4C0"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\X01\\seed_0003\\f45_trace_analysis.json",
        "sha256": "961BE2F9EEBDF9033059995E4E7355FA53D20C7C9AC0B84BDC2525E2F5CFA086",
        "shard_sha256": "368525D3F88754A2B7BED915DCD3FD5ABA395FABFCC6FBFDE62D0361A32859AA"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\X01\\seed_0003\\f45_trace_analysis.json",
        "sha256": "771613E2E82A00D76EDDCF248FC7C4020B6F0838BFE42BDBDF556EB824402A9E",
        "shard_sha256": "C264FB4372B1237BD3335D395D899254F86FB422DDDC0CABB8F1C0F74B66FD8B"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\X01\\seed_0003\\f45_trace_analysis.json",
        "sha256": "1292156A1653FD5D9FA2E40CDAAB82F6B2DB197684D7486BFD31C502B811ADC9",
        "shard_sha256": "740D3E535BFC09E9AF16B1D9A4379B8205A3EA8B43550736DECABCEF42B3AC83"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\X01\\seed_0003\\f45_trace_analysis.json",
        "sha256": "1D0B2EAE5B58AB0ADE898846A3EDCB57F19D6D2172F7722CC6B7FA2FCFE69653",
        "shard_sha256": "0E6852E5925C247036CDB373481AC4FE7B847AE61219060114A0A585A8494755"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\X01\\seed_0003\\f45_trace_analysis.json",
        "sha256": "BA65EC551411201F48D9DCA205F245964CC2F84CC0F97572AC27A89205240A0C",
        "shard_sha256": "28CAE7B80067C6AE876EF60AD0CD4C9ACC25C70C9D5F50673FEA96ED5F196251"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\X01\\seed_0003\\f45_trace_analysis.json",
        "sha256": "C95969687C14D1F70AAAAFCC33CDFCE6672DFBE40410F18774483A1764B394BA",
        "shard_sha256": "069EEAACDC1133F7A092070A3204B2AC33EB4B60CD8143BEB4368903FF9D931B"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\X02\\seed_0003\\f45_trace_analysis.json",
        "sha256": "19092B0BEF4730CFAABAD251619DFAECF602092A9EB789614975ABBC48B281BA",
        "shard_sha256": "6A3D5F8F9BF696F438C83F7A8665BD9DC964B8D54550D662ECF1CDB42E21C6C2"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\X02\\seed_0003\\f45_trace_analysis.json",
        "sha256": "167C925050695F7456740F31CAAE6E82171F0BF11D86F980A7E5AD2A01517D56",
        "shard_sha256": "3C942A62A973E533CB4AA232344084EE4B98300556B994C152EBB9A664AE19E9"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\X02\\seed_0003\\f45_trace_analysis.json",
        "sha256": "172A6EFC43C6D20B414F57A4EFF9E419CC2A5EE48247919774CE2BF65589A34D",
        "shard_sha256": "13BDB13135483AE619DC428A4EA37DDBEA46CB79B76B0904D19C8937D817A36B"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\X02\\seed_0003\\f45_trace_analysis.json",
        "sha256": "16093F6DEDD4A72C4EAC15869BB66FCB87450DBF9B3E8E1F1A2DDF0977B60FB0",
        "shard_sha256": "19DDA12D28B7F4229B6CB441DEB81918C377761F8F0E774C05D5FBD39E77A418"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\X02\\seed_0003\\f45_trace_analysis.json",
        "sha256": "A6220FD4828F6C0F861461D88F4F73F10C56A4FB2F338DA1323BC855187CAE09",
        "shard_sha256": "AABAA8259B4EC85C4D4B56B7F6A95DB1A83085D8C9CF42090978D8FB98309677"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\X02\\seed_0003\\f45_trace_analysis.json",
        "sha256": "F17B965F63A1AB44278C9DD54864292DBDDF2F8CB8AC15D4409334E54FC8F72B",
        "shard_sha256": "59A537E77F106DDEEA2708B008A1F99E89EEF61C57DEC4342F183A754A22B484"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\X02\\seed_0003\\f45_trace_analysis.json",
        "sha256": "37D2C9352342069FA7CD6092EDD9180D3FB6A852EE8BC683B2AA7D7634396186",
        "shard_sha256": "3AB9B3A431EA2AFC847273673857B838FF4BBF74AB107557B291730CC353C211"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\X02\\seed_0003\\f45_trace_analysis.json",
        "sha256": "99E56117718AED00D826275E4FB094DE21145C93D4D39E00FAAAA3BF3E4948D5",
        "shard_sha256": "065F6578CC90362C53ED4AC4D1E4EF5F07D457A478CEFE8747C9911FDA430CEC"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\D01\\seed_0003\\f45_trace_analysis.json",
        "sha256": "11D0E37E50B47DDDF4630CC29DEF737BE6BC73AAE8F3C1194C6E2284FF9E4D6A",
        "shard_sha256": "E60A37BD92945226C18379376D410550178B035FF12E6D23289AA58437ED2AE5"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\D01\\seed_0003\\f45_trace_analysis.json",
        "sha256": "3CC21509748EF29BA2D5BC715090CA123257B3863976109A9FDE834E52D0AD6E",
        "shard_sha256": "D4506F46FB5B3C28EDD39CE4009D3FFC0033A852A82209F54B6D77906B660C94"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\D01\\seed_0003\\f45_trace_analysis.json",
        "sha256": "11265999BB2FDB76088B7912CC38F8B9612BC344FEA410BF340205D285DEE7F9",
        "shard_sha256": "EF41B0C4C83ABCBEC9805D832E226025ADED6ACD21A781D0931562298156D60B"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\D01\\seed_0003\\f45_trace_analysis.json",
        "sha256": "08CEDD1424B00D063C22606A1DD496402B338B365E0E55ABED51110B06F4151E",
        "shard_sha256": "247629145EA4316A6CF00FEB4D1A68EE0E462D3A9D4D9393F5F498D26B964ADD"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\D01\\seed_0003\\f45_trace_analysis.json",
        "sha256": "DB2DBB3CAF55D10D3514C244A26AB58B84F17F085DA8BA176D22E6E366552CBF",
        "shard_sha256": "21C6C1718E833CC2DFA41BC7E9A91DDF4A47D96491BAB349A58C0EAAF764943C"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\D01\\seed_0003\\f45_trace_analysis.json",
        "sha256": "B0C5F95577E4D42A4ADD2D357E7E2A940C8538B84A775615B5639A639D3AA2D7",
        "shard_sha256": "43FC1E21F8183B08D031C4CEB6CA7E47395AD5FED0DA2CFBDBF87224E3F688D8"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\D01\\seed_0003\\f45_trace_analysis.json",
        "sha256": "3614139393517B0796CEA98C1FD0CE71B9E87237F26DF21694D95221FCEAD350",
        "shard_sha256": "E08C15664DCCBA373727AAFBCEA96798144C6676844FE759422B84B027EAE5FE"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\D01\\seed_0003\\f45_trace_analysis.json",
        "sha256": "E7D4FA4314920BB1DA6B87B3C762C2E038C246B61B3D3629F367C170AD3AB6B4",
        "shard_sha256": "E21D9C5729CFCB9F5D48D879E57D001AF913BCB73348B4722BFDCD4FAE5B150C"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\M13_EXPERT_TRIPLE\\seed_0004\\f45_trace_analysis.json",
        "sha256": "A268D77FFB70A900B2B9D260A67414663DFFD6F0D2DCE898FF48E4BCA2D98B04",
        "shard_sha256": "D3CB5A530A84E76306309A024D5FD2C7801268D3F5E9365CECF944F56099E494"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\M13_EXPERT_TRIPLE\\seed_0004\\f45_trace_analysis.json",
        "sha256": "4FDBECA1F742F15D586EE901E78766DDD4F44DC02F9C70EDA12F88A41FB85B68",
        "shard_sha256": "C560EA0EACBA7F7251DEC82D08FA99ECB6E26C2F76F35292BC0A62D13E490195"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\M13_EXPERT_TRIPLE\\seed_0004\\f45_trace_analysis.json",
        "sha256": "AD95EA2F383EFCF49A26036FEAFF044D9C3E3397660BF4B0F5B14CC4E152B2D7",
        "shard_sha256": "B8D1EA3233B871E2B3AA35A899D3DBA60F6E6BCE8B1E547D8001D10EA50719DD"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\M13_EXPERT_TRIPLE\\seed_0004\\f45_trace_analysis.json",
        "sha256": "98801B3FB8A8AAE4F91C5D03AF5EA1B49CF9516220F22B7D8E302C2B1F97B0B3",
        "shard_sha256": "5347F4634BD7EBC99807935C5CBFDC23BB1CFFB1CAAE16E755C04D0A006526B0"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\M13_EXPERT_TRIPLE\\seed_0004\\f45_trace_analysis.json",
        "sha256": "93801F7F88920DFDF466918C27C98C4B4BD8E2D4F4CB4CD236735D7715B3CEE9",
        "shard_sha256": "43F2D178D70D1870883B3BA4E4F329D8F2319EC8538D21C815AEA8374F692C73"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\M13_EXPERT_TRIPLE\\seed_0004\\f45_trace_analysis.json",
        "sha256": "EEEA3C56E53485A74117AAEDE937726723E58BD71F7820BE0C9A8F4251ACE5AE",
        "shard_sha256": "89F423CDECAAAC2C523CA46C8535E07F7DB9A88CB13791A3229E11B2176A4E81"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\M13_EXPERT_TRIPLE\\seed_0004\\f45_trace_analysis.json",
        "sha256": "0DD21C971315D603017801114D4118609A44610A4309EAE0FA786004A49821C0",
        "shard_sha256": "ED446C0B0B09B54AE1B9B5362AA3EBEB304692BC0FFA56E70FE714565B30B9C4"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\M13_EXPERT_TRIPLE\\seed_0004\\f45_trace_analysis.json",
        "sha256": "F8A34331F5BA92B3F5A76FB0CFED96B059D24E3EDFA83E08AAFA673F12C11C85",
        "shard_sha256": "AC806FCB4567C382DDD792EE5B7BB0226ACA6CE8FC2BF94B68FF5E8D5C60F49C"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\X01\\seed_0004\\f45_trace_analysis.json",
        "sha256": "5C4ADE8D961BDAE3A3C45D4D086D725B79EFC191762CA0D5C8E5EBA81C8C5120",
        "shard_sha256": "98E9CE2B54E8835E442FFE5B38969871F89C0C00665A3968B34C282C8ED49C72"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\X01\\seed_0004\\f45_trace_analysis.json",
        "sha256": "7744F05BB781E0ACCFCBA82E5457FA7746DD02A323BCB3795DD9769F175C4DCC",
        "shard_sha256": "8D93CB8E21EA4E107277E3C4CCBB58A09FCB180A6FC29C6DD9664E5A9D27B467"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\X01\\seed_0004\\f45_trace_analysis.json",
        "sha256": "643EFE9118BB9600D55B2DF5DA3AC71903FBD7962EB90094DC562579FDCA38A1",
        "shard_sha256": "0B988E2BEC6A1504D93C0A093B6F579367CD9893957932E040D202921B8FA319"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\X01\\seed_0004\\f45_trace_analysis.json",
        "sha256": "5497A433867804634A35EDCDBA7A18F241E2476F2FA623BCF28B7474BF5D08B6",
        "shard_sha256": "B7BCAD6AE75BFA36D8CC643AB128C76BB6E48581B788CE8C23692001F0E59956"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\X01\\seed_0004\\f45_trace_analysis.json",
        "sha256": "620CDD78E76EF4AD339BD8E215E2B46D925BCDF6FEAEE4FD82B926A0FEF93C24",
        "shard_sha256": "268A0AB7200F11B083837F4DB6F79592F5AAD4E1C8515B33237E19C486347AE9"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\X01\\seed_0004\\f45_trace_analysis.json",
        "sha256": "E913847C00106696F37B3A39ABF125329A4220EB0BD461FD4D6A51D767868344",
        "shard_sha256": "CE26D53E4FDD7389FEE8AB86516B2CE8B44D95B12453653EE686B8BD3E5FF339"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\X01\\seed_0004\\f45_trace_analysis.json",
        "sha256": "F639E03EFD51D7780DA8872C0908E50EF619F9C99A43D0A4F0A7D6E9A6160BC5",
        "shard_sha256": "B805EF4339A29D1B1B5077796844C5089CDD3B16BBBE339BEB1A8E0065488E2F"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\X01\\seed_0004\\f45_trace_analysis.json",
        "sha256": "90AB54892DB1F4C8E19402D9E66E9FB919068981183D0F06E0242908023F2A16",
        "shard_sha256": "EE03288166ED6CDEC264EC66FDB123B9FDD9CCE8A3542785C1D1FF03B3FA7751"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\X02\\seed_0004\\f45_trace_analysis.json",
        "sha256": "B1CD120BDA247E84A68392F807FE21033311CEBDA2FE513798D0DDF2D15120F8",
        "shard_sha256": "FDFCBCBC68B51FCC55B432A06E91A9E501AD9D680CD613F15B06F044CAEBADB1"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\X02\\seed_0004\\f45_trace_analysis.json",
        "sha256": "5252BAB151E83525C11439BFACA7AE0DFF9A2D4BF78E969B361BC5AD5B9F22BE",
        "shard_sha256": "0DE677870EBB9333969F9623BCFBBA8DC5AD0F329E10B5A41AC0BCD2D143CA76"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\X02\\seed_0004\\f45_trace_analysis.json",
        "sha256": "9129D09C9E6E3FB178B483DC45C445F1E78E1AE670121DF136C871451EFFC6AE",
        "shard_sha256": "F9C02BA40673C042C6AC2552DEE3B31853570CCE03A7F82F392CAAED5E7A172F"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\X02\\seed_0004\\f45_trace_analysis.json",
        "sha256": "830118437BE57104B144906FD5666EE6A3C4FE6680733316E157B0BD22665B2E",
        "shard_sha256": "EA2C6594A4A0A635474F79F4AAB49335B72DEA5A351145C63034618DA944E8E8"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\X02\\seed_0004\\f45_trace_analysis.json",
        "sha256": "1D4655F3CC86C4505D25721E8006E4AC40B5385E0098D5C505421298DEA6B02F",
        "shard_sha256": "F0F70CAE73C35DAE0507046E0CF2B34A4B43DDFC06C62C888E1CF473423A2592"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\X02\\seed_0004\\f45_trace_analysis.json",
        "sha256": "B580831A53DFCE0DD223F6537BDBACB57F41ACF6065DEF546EED60996D594FBA",
        "shard_sha256": "E7BF6F8D28DEB50C577D82448FACB23653BC041FA85082DEB0351CD740BA8138"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\X02\\seed_0004\\f45_trace_analysis.json",
        "sha256": "444D97EFDE1B1DEA9065CBCA25AE3BA60767A8A4DFAD5E5DF452E425E441C5C3",
        "shard_sha256": "7DB503C43579ABCB0F1A0F63B3BDD82A7F59E6B0D4A96F1900165932A27A05B8"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\X02\\seed_0004\\f45_trace_analysis.json",
        "sha256": "CAA4AF65E5FD9080682DBE552E015AF35BF0E540625C26C016C739A82AB9D69A",
        "shard_sha256": "45A48852D8D871B827A053F0448ACAC89BC4C81B97997E61C0E4534F57687DD3"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\D01\\seed_0004\\f45_trace_analysis.json",
        "sha256": "832DE9E004CC89801A8337E1B61B98E9670FEECD1E87D9B760C1547B3D6C2EED",
        "shard_sha256": "D6799CF0640AB10BAAADB4AC18F648214E16414682EE95F263FC17692AC766B8"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\D01\\seed_0004\\f45_trace_analysis.json",
        "sha256": "7C72AA2B48785DD8BB21C9A806F4232C98092A605FEDDD732647271293127DFC",
        "shard_sha256": "EA296CD7DDC6DFD62D6CF6FF6F27692B5F6279FB3025FCDC3132CD89702116F4"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\D01\\seed_0004\\f45_trace_analysis.json",
        "sha256": "BE4A922C387CB7D85337C70829676E281B19461A78F5AFBFAA8709E23BA1DD99",
        "shard_sha256": "F75C697B1B5FFE312EDBD5B054637FDC5FFD51E13D348848EE43B654263E15B8"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\D01\\seed_0004\\f45_trace_analysis.json",
        "sha256": "12F5FAD905A679B452E10836FA91BE1A1D460324F52A9DAC4564384A2B4C1D46",
        "shard_sha256": "B3FCA30C06E7C439B56DC3A0FD7365B7A64B9AE0EEE3574D77AEC95CA97DDBB6"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\D01\\seed_0004\\f45_trace_analysis.json",
        "sha256": "1A4F2394CCB3FC7B85744B0FE1F1998017389EE44AD84B4E91CADB0C65ECE6C3",
        "shard_sha256": "ABD5B2BC98AA63C47C8FAA4E825F06E88068F67663E1E75C74BAC3ADD57155CE"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\D01\\seed_0004\\f45_trace_analysis.json",
        "sha256": "C246BBBB48072624FD998E7A84BBB08E7725BED5EDFC0C30F6E0AA0D28302635",
        "shard_sha256": "2247713AE741CC7F4965DCCF5BCE12EEF295712F72F9D43F594ED83A6A662056"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\D01\\seed_0004\\f45_trace_analysis.json",
        "sha256": "E3E0F3F35F139C82F1AF0EF721F216A0888A415F297C4E6C35DC168B427C8D85",
        "shard_sha256": "6A36E680E4193931737153C491024DE45A1D3C102D7230ACD25BDDB8830924B7"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\D01\\seed_0004\\f45_trace_analysis.json",
        "sha256": "9D03097BE8381C093C644A43144AE55646A1E1FB6C64E55AA06BF78158D36F3E",
        "shard_sha256": "33B11F2ECCCE713B376C1BD76C96A59E7E402689AD79E682530420FD006C3F56"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\M13_EXPERT_TRIPLE\\seed_0005\\f45_trace_analysis.json",
        "sha256": "62330B6EAA5E951060A5EE5D42534B5759BE9458513040BA0355D5809CE9FCF6",
        "shard_sha256": "02CA603078F0BEA1F8B5D743C4572ABC0E9F71D541433CD41DE291A98D617953"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\M13_EXPERT_TRIPLE\\seed_0005\\f45_trace_analysis.json",
        "sha256": "9ADAD986534B39722E5F4E69082490029E02A89D11FA86449CE61C762041D25A",
        "shard_sha256": "2BE08F6BB16CF31EBCEE67CD6716A567DD0D3A497B2BAEAFC9B9DEC3F5B4CC7E"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\M13_EXPERT_TRIPLE\\seed_0005\\f45_trace_analysis.json",
        "sha256": "E662B14BD635E53A1B56F98DF157CDB4F146B216568603FBF4C03E051AC495D6",
        "shard_sha256": "F6FEA97CC34486DCD10921152C61992D1F20D42334C3BB60CE469F44B2928BC3"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\M13_EXPERT_TRIPLE\\seed_0005\\f45_trace_analysis.json",
        "sha256": "6EB176F001AE9188D7EDB77E28C2F410D9898AFE55B43CFF9DBA35C93B9016D1",
        "shard_sha256": "FB0515DD6802C1D6756153B9AAEE7842B665865C9DC75205A72C2B2167F5BF5C"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\M13_EXPERT_TRIPLE\\seed_0005\\f45_trace_analysis.json",
        "sha256": "2ADD1B48B40D66D3745D61E69D06C15ECAA33C03D9FBFB2E3549E378BF98A09C",
        "shard_sha256": "8F6DE0050519B3CE0C4F9929256E1F1790712C7F8F1E69CE08FE85271520D104"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\M13_EXPERT_TRIPLE\\seed_0005\\f45_trace_analysis.json",
        "sha256": "16251B5F662F82BDD6E4106E706EB31E957F6DB95D178864DE19E5014A862126",
        "shard_sha256": "66C7C2451FB1F6735D9D4295696068FA9D2074B397047A46ECD1D6734F843D13"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\M13_EXPERT_TRIPLE\\seed_0005\\f45_trace_analysis.json",
        "sha256": "E5188771B8560598A3443DD69E5BAE2CE382F066B671C9C53C799CFFCD43DF37",
        "shard_sha256": "773C53C9CA3C628D0051F25C2CFF866E98D6C181077DBF2688C128CA3C468A00"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\M13_EXPERT_TRIPLE\\seed_0005\\f45_trace_analysis.json",
        "sha256": "E41850715F3746DC219E3348D1CD1BD281389E0373E49AEEF40B3697FF9D572F",
        "shard_sha256": "E2401B3D3EF0328CE3C3888C8C03A3CF54D6516FF4FC8ADBDAA431FBB2957A18"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\X01\\seed_0005\\f45_trace_analysis.json",
        "sha256": "3811B1FD756B23B757903FCD83CD2D5B73781FB84C2AA770F859BDD9C853F4F0",
        "shard_sha256": "C706B83ED0C367DEB15617D940212E8F8FE487F2796719F0C13A0890543A2AA0"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\X01\\seed_0005\\f45_trace_analysis.json",
        "sha256": "4BD96DAF940FBF9E8BAD5D60590566A62E07F077E34F87B6B5EFB07492CE4320",
        "shard_sha256": "AA49D9B699F66995793A703F9B8C29582723D0BEEC2A27B2C97B8A5D8054402B"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\X01\\seed_0005\\f45_trace_analysis.json",
        "sha256": "8216F38132393494951C046829DF4E63F17302E5AC7E23BD17BCD86E6576A6CE",
        "shard_sha256": "49AC224B01C491480EAC939511C745AA0937B722EFB1F7C4B17DAC8547963F56"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\X01\\seed_0005\\f45_trace_analysis.json",
        "sha256": "99CDA4AB375B73396F4C1E41711FEC111ADDE6A78ADA3FB39549E812494A6328",
        "shard_sha256": "F22947DAF9B41DACEEFF46BB1E247F99399DF188A2C17EF735B385DF5195B491"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\X01\\seed_0005\\f45_trace_analysis.json",
        "sha256": "5F384511BD60EE6BEA49ED630E9654E1D2C0DF538787227B7C48CBAED3B27B19",
        "shard_sha256": "92FD509A6139CBCD45E2850A69061BD20A6FCEA3305F1B42C348469334A409C9"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\X01\\seed_0005\\f45_trace_analysis.json",
        "sha256": "B06AEA5EE6AF87C7B777A161AF356948984E9E4CFDE67DE762870AA240703395",
        "shard_sha256": "45DDA5042EBB29CE508B8E26BA3BBE4920A3546D4B4CF8B349872C03A253C980"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\X01\\seed_0005\\f45_trace_analysis.json",
        "sha256": "F9DB99D94EFFA3B237E70D710E0F99602B49A0F315C770CDD12B538D771C2254",
        "shard_sha256": "CF615CC87DBAAB8FAC15035048F052F2B6E85D0D96B8EE7105A2C5B1B2CBC182"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\X01\\seed_0005\\f45_trace_analysis.json",
        "sha256": "27DA2C3BF439C8B4148E16CF720F363299717658A0D1EC8AC79264710CFAB210",
        "shard_sha256": "D84DD9D6BF4003CC06570F2E9FB454C4A0CA7EF0C97CFC876240C6DE137F525F"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\X02\\seed_0005\\f45_trace_analysis.json",
        "sha256": "08CC69EA46BE47A7ABCCE11C61E175EFB3DF6CC3A426AC3EF07E63A81C2FAE27",
        "shard_sha256": "BA8A22BB17F7D06EFBECE9C9BFC3AB4DC589BF97457C382112F5CFF77DEF870B"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\X02\\seed_0005\\f45_trace_analysis.json",
        "sha256": "FCCD06175961EDC2A88CEFAF9D3226A78BC6EF194F86F696E86BC57792BF1721",
        "shard_sha256": "74E307CB4B35A2B2308D27E254EEB213305E6530178A3639A2C3D5CF51C0856E"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\X02\\seed_0005\\f45_trace_analysis.json",
        "sha256": "FD953604E58393BFDBA4C8C2CEDD172399174129E02753EE3B198E87C0D27972",
        "shard_sha256": "24138323B3CF0947D7EACE656BB512CAF245ECD07D55454521EEC36FD6068B1A"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\X02\\seed_0005\\f45_trace_analysis.json",
        "sha256": "7D3289B8D617FA95FFD32F372A055CDBB57FA1820D7616059C2E5A0FDCB07BE4",
        "shard_sha256": "7D4ABC2D172B81BAEC1E2ED6E2CF1D064ED430C2E9A69DC1BFDF4A1696045D3E"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\X02\\seed_0005\\f45_trace_analysis.json",
        "sha256": "4D804373B3EB779676BD15AD67B2B0C84A2A8D81C42ED901DFCFAE7347F70488",
        "shard_sha256": "5E4F879DDC379F7F32071B3A5CD472FC68E3074BCA14A9FBF0F0168984BE7D7E"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\X02\\seed_0005\\f45_trace_analysis.json",
        "sha256": "92A0975C9C28CF752DE6AB5A7A235702C4A0B5539FBF493AB5085466385CE74A",
        "shard_sha256": "87FF11D9FF2EC150B7C0974E42D115E0045F694247C5F86A9328EFF41C1BB81D"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\X02\\seed_0005\\f45_trace_analysis.json",
        "sha256": "FFF2B09B6CFE1D969A2AFBEFC20933A46924B22CAA7416B3B9284F4576C2FAEF",
        "shard_sha256": "02C41D2A83C52F941DAA8A8657BBB138B2F4349D0DFC24DE09E52AC530C3B207"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\X02\\seed_0005\\f45_trace_analysis.json",
        "sha256": "67A0DE6E48082FAD2081D9B0C4F1521613B79AA1A072AD2C1BE6CEDC5F330B5B",
        "shard_sha256": "62010B70A6B57DABD2DBD69BB87B86A0BE5AB4D8CDF9CA4E5BC3F1CEB5E6100A"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\D01\\seed_0005\\f45_trace_analysis.json",
        "sha256": "0DE9A0E735963325098154446D4064A73C99BFE205EDEDFCB4DD1A0D7F640527",
        "shard_sha256": "EB9C32CDE300276BC4C60F087386987057B7625CCC47DD9E22692273AC9C674E"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\D01\\seed_0005\\f45_trace_analysis.json",
        "sha256": "51A6FB0C7C283C7F6153761C078AA02C5DEEF3C17ADD7948319FC1DD8606FD01",
        "shard_sha256": "FD5FBD6BDB1F41D3AB226BE8D9CF8CE3044B4DCE1FC24943D14D14AC61DBC814"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\D01\\seed_0005\\f45_trace_analysis.json",
        "sha256": "001F6C4E6B4C3FA2A1DE302FAF5067F7DE2B666B02F098F8267FA80806C9BA3C",
        "shard_sha256": "07D50DC4B255AFE8C80EF13C11746ABCCBFCC6F5179D7C54F1393DC64B191FD7"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\D01\\seed_0005\\f45_trace_analysis.json",
        "sha256": "6A846D23F543E611B2082EE3E83E31D511042C1E0E536CFD393E2CE6AB0A3D7F",
        "shard_sha256": "F7BA4D937281F2F51B6ED869934B4D1347E643EC7E5EB600714FEE00B0E33D7E"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\D01\\seed_0005\\f45_trace_analysis.json",
        "sha256": "CE6D29762F7C406AF36E5C3FED449D6601626BD7E31BD3CAA843A123A65BCD9D",
        "shard_sha256": "03C83F7BA99245E0A4F6B57F43CBCDCE54C8E2E786B0EA66DBE399FB4760E319"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\D01\\seed_0005\\f45_trace_analysis.json",
        "sha256": "D23462C04E3BFB2C67FBAF68BFBECF2B0AF30ACD2F9AD8B9D426DA84F1400466",
        "shard_sha256": "58AAB460599CACFC27D879EF30812E86E76C6DB31263670C2DBD8AB3BFC27499"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\D01\\seed_0005\\f45_trace_analysis.json",
        "sha256": "114206522E73515E8129017524C87095D8A2D943F9D857D8D96EA4D3423052B9",
        "shard_sha256": "035AFB4701EC2508727AF88DB3D251ABF931756C19C140ACB01AA2D8D49B7D38"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\D01\\seed_0005\\f45_trace_analysis.json",
        "sha256": "C7507D350884F7C224CDA1DED55ADF63049A88DF23636C8CC2B72EE2229AF471",
        "shard_sha256": "A5F7D04A69D31A2624B817995034461AD110B7C586D521770961F38E908B0AC2"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\M13_EXPERT_TRIPLE\\seed_0006\\f45_trace_analysis.json",
        "sha256": "98E3CCE730DEE980A555D0C5EDB7F00AC4725B81CDE348E53DD3371A23CE107F",
        "shard_sha256": "DA9471AE3D2CAB829010ACAC6672288417CE243909CF1A5C75D984D416C8D940"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\M13_EXPERT_TRIPLE\\seed_0006\\f45_trace_analysis.json",
        "sha256": "A2B42CD97F82E89263CC5D05218FE9BC2F5FB17984DA38D41252E2DB5028E4F4",
        "shard_sha256": "36BD41B35D37406FD817883A07CE4689E6E61360B347677735AF9391E1A98D34"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\M13_EXPERT_TRIPLE\\seed_0006\\f45_trace_analysis.json",
        "sha256": "334A82AC9D45E25EAFCCE27E04BFC633AE6747B8010A3066ACC0009FF7253A8B",
        "shard_sha256": "226091F39E1D8C4F07C5C2F011F27007A69488A70F145F705EB4F89C636A169F"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\M13_EXPERT_TRIPLE\\seed_0006\\f45_trace_analysis.json",
        "sha256": "CC39E7261DA40F8C72BC8C85556C131E47A0253BA39B1FB87B97CE7A6FB02B4F",
        "shard_sha256": "E5C0142E7B2D5E80899EAF81AF14C0EC88AA948F7C66C52CB5DD9263FE5E4701"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\M13_EXPERT_TRIPLE\\seed_0006\\f45_trace_analysis.json",
        "sha256": "F1FE55123CC8FA9BFF597FDCD3422D8061A61BB6EFAAC3E27004DE1CE630E6A8",
        "shard_sha256": "318C38F350205C0FD13F0C67343234F201A6CC9ECA1727B43B92DF276E8533EB"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\M13_EXPERT_TRIPLE\\seed_0006\\f45_trace_analysis.json",
        "sha256": "37810D43D93C5D8253A768F54801DD2895D7C9E60BD51B8EE8CF9F0954ABF59B",
        "shard_sha256": "5D68CB774E8E85F915FF84C68AE8B17252D75492EEF33B2CC943EA11ABCE453A"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\M13_EXPERT_TRIPLE\\seed_0006\\f45_trace_analysis.json",
        "sha256": "CE2678C644FDF77C9784F4582501CA9A2AD39ACB0B91411FA141D8D4A78ECB1F",
        "shard_sha256": "1CAA9D686B361163D36AFB14920EF6CFF05B9EF438F0E0C4E42CC8B415BA19C0"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\M13_EXPERT_TRIPLE\\seed_0006\\f45_trace_analysis.json",
        "sha256": "59F4D595298EE3B6D6893876F2E200D16ED8574104055CB787D617786C30DE65",
        "shard_sha256": "0158920238DAAD96593D6400D48A84D858AD3170A60AB348F1156AFC232ED0F0"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\X01\\seed_0006\\f45_trace_analysis.json",
        "sha256": "D7A65FD6D4886CCB1270E4B0D7FCF7CFB29E506BC1F096FA31B05275CBF413C0",
        "shard_sha256": "6665E43E8E454DB1FA58546616C939147C53FA4D27E3BE6D6A0E8AA414155D08"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\X01\\seed_0006\\f45_trace_analysis.json",
        "sha256": "DD927BCD2881E1E3C0BB3B2BCC507FA9518F78CA57BA35B6A7A11F4A1BC8610F",
        "shard_sha256": "B6A03DAA17DB1FADECF79454B6D9CDF5ECC173E7A6036E45260D8C71CBE89029"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\X01\\seed_0006\\f45_trace_analysis.json",
        "sha256": "AB10F6086C5DE00787B9ADA844BC7826A96C135C9433DB4B21B2F90357B774C3",
        "shard_sha256": "2100AC1B6C1A3DB744C37514A8CC552A580F3D78C897DDE3647B11125D3860E9"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\X01\\seed_0006\\f45_trace_analysis.json",
        "sha256": "F31DCB988CCDFA98B0331B095BC5A693A630A9A72DFDA47A95B5941C6AC48F26",
        "shard_sha256": "159C5048B247E255C42EA07B5B883CCEDE1F42FB8C16CC772BF838ABC837C098"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\X01\\seed_0006\\f45_trace_analysis.json",
        "sha256": "3B5FB5DA3F63DCCB14C89564B9D8E8365891D1F631467626DEFBC83EFDED4E55",
        "shard_sha256": "9D2C820DB466FFA294F10E99D9DC94C8602F917BB11F2221DF8D076B28E2E5B0"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\X01\\seed_0006\\f45_trace_analysis.json",
        "sha256": "5C320A47FB260110BC241B5BD86976A5C3CAA2C2195EAEC196E547FB349394D7",
        "shard_sha256": "E206CF00D7AE6F0D985E0913E8125318F3AFB9703F9D6100111BEB9D37F81538"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\X01\\seed_0006\\f45_trace_analysis.json",
        "sha256": "B1152C4CBA65917B9034E2E1E86A5FBFB8FD8419473420C7892AC8377484CE12",
        "shard_sha256": "8C1198B7893D45081025293C841DFDE5F81AD63B6D58745498E110A31E2CF892"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\X01\\seed_0006\\f45_trace_analysis.json",
        "sha256": "1459EFCCE24637BAFEC33C73B544C04BC4F73343BF020F0AF3090FEF880A712D",
        "shard_sha256": "20E5A49C41BFEA335FFB08B3B888348C2CAE2D46167F81B46C211ADCD6C9D33E"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\X02\\seed_0006\\f45_trace_analysis.json",
        "sha256": "00BB65B5899FF59C928465F63C195680D8E27018C0669EDF47AD7157E0595BDA",
        "shard_sha256": "56798EF754074C25C26C97398D96DD2A06C115239242F38A7A25E5D39A7A7B07"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\X02\\seed_0006\\f45_trace_analysis.json",
        "sha256": "9B15465FE4ED6DBDD568E6C3BF7C64421B7122FEE0144F617F427E694C803CAF",
        "shard_sha256": "C02E573C3C15453FC77BD9824CC3C91539AB9058E179D273989789D84837B527"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\X02\\seed_0006\\f45_trace_analysis.json",
        "sha256": "8EC4DB131155BCA0AADE462106B04F8F60FFC6887384B924260B426B415A82B7",
        "shard_sha256": "AC06C814931F009175C6792C2B87455F60E9AFB6E6CBD4F8F396DA8D010D268F"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\X02\\seed_0006\\f45_trace_analysis.json",
        "sha256": "7BA674517EC293B5CA09645493C9ACFF04AB75633A7E7973721BD3B9D81F3E4E",
        "shard_sha256": "672DED2423AB59DCF8CAE4BB844C5C9D1D439B3EC67A470A738553ECF63ED4A0"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\X02\\seed_0006\\f45_trace_analysis.json",
        "sha256": "6774B1295A3C90F002AB7657006AAAD86C6BCEB4095074254BCD3B400658A86A",
        "shard_sha256": "5C13BBF360ED272138DC409C48EEA824975C1FE1772CBC04DB119224536EA8F4"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\X02\\seed_0006\\f45_trace_analysis.json",
        "sha256": "479066D9D9C9995EF9EB651D382B23A4BDAB1A106FD83FA012A47C235D77BAA1",
        "shard_sha256": "48EA89C5920F9651C563903F763856C1E9B87C190C713D5BFA1DF9143C4A0072"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\X02\\seed_0006\\f45_trace_analysis.json",
        "sha256": "FE5B741A8C79394C4EE3515C8A63E2CD738E5B81018C8662BF5E3611E73D301F",
        "shard_sha256": "8133F3A577A59B32FB3367F48752BE19746D7F5D9DE5128810F250D98FE70CBB"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\X02\\seed_0006\\f45_trace_analysis.json",
        "sha256": "C94D5E6700C496BFDB02BD643B1E304FB4544FCBA05FD86AF7560D0ECD2AB554",
        "shard_sha256": "9CE1F4DA8193BD8B2580976D9876904CC8977277E366127E80AC83101E8863F3"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\D01\\seed_0006\\f45_trace_analysis.json",
        "sha256": "FF81BFFA206D16192FC10585D427C84389348AF90AA7FE8B1D2831E8D83B2C64",
        "shard_sha256": "ADBEEF07A9296E31481BB043F9D7C4B75B57609B01CCC0F910651FBB70DC7763"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\D01\\seed_0006\\f45_trace_analysis.json",
        "sha256": "6E3B70370E647BDA5FDEB1E14AD1D70BF6EBEDACC723FC35F048ACC1B0956FE2",
        "shard_sha256": "041F270382B4A6E88AA116C1CC7C78D8F307B90F834E8E9C2E4546EBCE9557A2"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\D01\\seed_0006\\f45_trace_analysis.json",
        "sha256": "2FA72BB81D93F99A02E6239432FD828F98404ACF55FDDE1A1CADE75CC141E621",
        "shard_sha256": "44A0E7878233342784C062DB440EBD7B50F53C15BA59328DE3F91AD3F4F0EC11"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\D01\\seed_0006\\f45_trace_analysis.json",
        "sha256": "BECEE2C9E59E5C280D666C94673DC2CD25D47AFE97FA3810DBC7E925612905E3",
        "shard_sha256": "8CE60468C163FF4ECE95DC7D56C53C40F74481F0929824C610CFDC4CED8D6DA9"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\D01\\seed_0006\\f45_trace_analysis.json",
        "sha256": "4C728D3A151E1474D4C35AAD3785084FAA6C7CE04C1A92217973F86495CCAFAC",
        "shard_sha256": "3A8833452CC3E4452B4D08E684ACE40A65A88DDA9E9EC539C91D1F7C69F9CE31"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\D01\\seed_0006\\f45_trace_analysis.json",
        "sha256": "E5E10F449E118242C5EE0B88802B83E877AB299920B1672AA6316A53D0BA95E2",
        "shard_sha256": "0288E9EE00831BFB9557551113A0FD199DB5A411EF641F4BFFC60CB7055E563D"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\D01\\seed_0006\\f45_trace_analysis.json",
        "sha256": "65EC021379A32BF892AB64FDABE13959AEDE067135D458DDE9482D927A0B6228",
        "shard_sha256": "4FC577C6FFF74EC8FD37E3752B4A29567820F74ABA515ED6BC5FB1E79BC5F159"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\D01\\seed_0006\\f45_trace_analysis.json",
        "sha256": "897EA90DFF6F80C00CDEFBD7040442C2B02F5EB2A71B5CAF7319C1F64C595BD9",
        "shard_sha256": "B609F18D23EDE4F5B65D846808B1D73F0710B2DEB5BA3CDCF166A33F6D5E24BB"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\M13_EXPERT_TRIPLE\\seed_0007\\f45_trace_analysis.json",
        "sha256": "7E1C431B0FC3F6BB4595C2326A01A65D409205C0C1CCAA42C00BC00384E8A543",
        "shard_sha256": "7D5648863FEB1D0C6A3D9F3C0C253893A8F2199CE2EDCEFEC6B29550092D3892"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\M13_EXPERT_TRIPLE\\seed_0007\\f45_trace_analysis.json",
        "sha256": "C6B450EC343D9DD566B414C7C9B55FD4AA37A7405D05A24D18D3E58AAB6618E5",
        "shard_sha256": "D890976023D285A0CDF476D6BB59289A89DCC841650750C5AA058E98246B3582"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\M13_EXPERT_TRIPLE\\seed_0007\\f45_trace_analysis.json",
        "sha256": "536873BAE976770B726EE9E24743865C7F8592D0B5E5F5D162B8AAE8DF005EE5",
        "shard_sha256": "E1135D57251B5B585652C21D4E2D268B6E93F71C106677B7EE852A6695C9436D"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\M13_EXPERT_TRIPLE\\seed_0007\\f45_trace_analysis.json",
        "sha256": "805C2FABE766AC880EB9C88E7B31C1561B7B4576F0A26F34A03D21245D92E6C6",
        "shard_sha256": "D685E89D9453326CD8E92425427AD3C8784C8156D62C8CC0845843F1B8DE8A98"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\M13_EXPERT_TRIPLE\\seed_0007\\f45_trace_analysis.json",
        "sha256": "278E1007101C0CD379AFF20ED43244D0BFA38CBA64E586A436CE561F69C95038",
        "shard_sha256": "279DBC1F0B02C7CB4697EE640127335B0924EF251F5C5F0A176ABA2AD70C391B"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\M13_EXPERT_TRIPLE\\seed_0007\\f45_trace_analysis.json",
        "sha256": "E1AD225A1FAB57F2BABF2EBABCA68A53348127364C4378B487F5718203F37298",
        "shard_sha256": "F6524E0E052F0FCE6C5CB329C80955DBE7644763D2122DC60E1503F3FF4165C8"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\M13_EXPERT_TRIPLE\\seed_0007\\f45_trace_analysis.json",
        "sha256": "C08D1B1506B47DDE8E2FDAF66754E0B5077E9619513580837EB7DA445B05BC37",
        "shard_sha256": "1781D0A1B1C687CDAE0AEFD166186A9D66EDC3E626F787FFB6C28C7908F38959"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\M13_EXPERT_TRIPLE\\seed_0007\\f45_trace_analysis.json",
        "sha256": "2104D041D2F8711F28DF9FE49A4AF73CD0C3E94842CAA393ABE458372A753CCA",
        "shard_sha256": "8AA4528A02685C6AC85CFC71FF34AA036C962A976B1859BAFBC96958E46E3BF8"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\X01\\seed_0007\\f45_trace_analysis.json",
        "sha256": "83695FC611FAC406D1B9472C01C5418A967289869C60D1E8F3AF527EBEDC54FC",
        "shard_sha256": "D2A85655F1FB7985C696E418AE2F03C822BE50324EE752BCCD15B35A92A5D6EA"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\X01\\seed_0007\\f45_trace_analysis.json",
        "sha256": "F224B8A981A2F4A4A0F9EEFF07728AA7840ECE7B78643438EF53BD33E372D2BF",
        "shard_sha256": "FDBFDF2351156CBD93B587C1BD08CCE3B424927CA5A427E27227E5138952ADF7"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\X01\\seed_0007\\f45_trace_analysis.json",
        "sha256": "406AEEAE3A5C8C7E0E6D0A20234C1FEA4C4B473C251559E6DC584B2DEA374E75",
        "shard_sha256": "92AB18B15A82019FCA3A44086F4C2FF834B3D9B5C5158560AD6B54811F519324"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\X01\\seed_0007\\f45_trace_analysis.json",
        "sha256": "63FE3247F0532F46F966832DBFBFACDBDE80845205F61D896E21D91272C0F7C2",
        "shard_sha256": "2E745047EF07954A325F9BBB471050C6E7CBDE53A63BC1A9F87D6285B840686E"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\X01\\seed_0007\\f45_trace_analysis.json",
        "sha256": "052EBBB429D033664D9256472ED663B5BBE55CEECED9502420F62D0DF3B9A43D",
        "shard_sha256": "8A7792E9DB9380E0C8EF165EE473E4EEEF91C605D3172AA5CA8B6F884CA45BD9"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\X01\\seed_0007\\f45_trace_analysis.json",
        "sha256": "C8A711ACE2D8E25D3098D963F93068C1ACF94DD997DB8322FBE4038DBA815E2B",
        "shard_sha256": "676DF73EAEE8A4254F6438E3B413E2AAE8F2BB1865463009BE33A9FA820E3050"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\X01\\seed_0007\\f45_trace_analysis.json",
        "sha256": "562EE0AC29617CD0C3618E3FBF2B734F9F801A8806219423499D698199FE56B3",
        "shard_sha256": "EB2FFDAEEBA0F78ED106C851B1AFCA7F996FA54D7AF02A1CB1CAC986403CB41B"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\X01\\seed_0007\\f45_trace_analysis.json",
        "sha256": "E803D121A77EF4D5BD7797D3BCE6B34DE16988EA2828EC539428EDBB9250E99B",
        "shard_sha256": "9D2A18474F71A7AC04CA6CDD1939A07C6CAE7604A04DB0C4A0D3059D249483D5"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\X02\\seed_0007\\f45_trace_analysis.json",
        "sha256": "6CD604BE16B64A081C1897215547DB711A0EEC185498D715AA9219CC6793FF13",
        "shard_sha256": "BF25EF5A2CBD438FE30BEFA47CAA058029B1167F4E14AB613F5EC401379E3DC9"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\X02\\seed_0007\\f45_trace_analysis.json",
        "sha256": "D0914B00DA2583EA46162817F78CAC682426708CC3C80368B37E14D9B3BB093D",
        "shard_sha256": "0BE4D87C73904140D4BB8BD8A582D178BC495E86449D5F1F45645C095905B1A9"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\X02\\seed_0007\\f45_trace_analysis.json",
        "sha256": "C66E58AE54B4AEB401F55323C06CF27A0BDE96423FF6E3D326BD17AFF503FEB4",
        "shard_sha256": "2689E443ED80740A8CD9A9ABA1B0BC956FC20DAA1807AF3E094D899FBEA82695"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\X02\\seed_0007\\f45_trace_analysis.json",
        "sha256": "AA0C0520EA71FD8D1E602268D10B55ACC033249515DD3C2B7AE3A19F89B2BFFF",
        "shard_sha256": "A8D9FE30DC8D70DA75026AF74FDD7B2A4BF92F93C760A4050337B7B43C2ED877"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\X02\\seed_0007\\f45_trace_analysis.json",
        "sha256": "6E8BB5BD60F1BEB81205FA45BA9BC4F8BC4A7C9B5069BFE6164BE2CC6A4A66A1",
        "shard_sha256": "95FDB2BC0D285C6E266EB6662ACB69A723F750CBE21920657A90A3B63D32575A"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\X02\\seed_0007\\f45_trace_analysis.json",
        "sha256": "C8F9AE1BAEB619C0C8981F5B376B798978D3D783892EA3B611F3596F278CE72A",
        "shard_sha256": "DEF3E55A3626D7A1E282CB7F5A6E406FDB799DC106A4E9157175BC049FB3281E"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\X02\\seed_0007\\f45_trace_analysis.json",
        "sha256": "D1B6E7E1D1415F4B18E849924F31A1165C4F88518311BBCA2DA24D8D22332CD1",
        "shard_sha256": "D6E5F14AE99366B0B8227D7D53EB8DFEF3BC56116488869C6FA60767DFCBC0D6"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\X02\\seed_0007\\f45_trace_analysis.json",
        "sha256": "A86BD2623FE864E329A13E0BDE12C2D6A3F06F09BD3BA1848878021859EAD237",
        "shard_sha256": "CB5E9DB1169ED506FA2A9B450C91DDBA6FA720516EFD382A463842F7FD86342D"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\P\\D01\\seed_0007\\f45_trace_analysis.json",
        "sha256": "D2EE02BAFBE8FA458513C1E000E3CC91306FAA1190A48369550727ADDB215D16",
        "shard_sha256": "95CF75B78D5DDB50ECDB9E9B9F072D187C0AA2FF26E1FF4A3FCC343ED3C8F8DC"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\H\\D01\\seed_0007\\f45_trace_analysis.json",
        "sha256": "25F2D5E97A74C608FB2B67A7C76FEBE8F5E4847CF04DFC2DECA9884496B4C46D",
        "shard_sha256": "0AA009B9B0EE1FD5BAA36AD98B9B94A53F988D5C2643B977EC333EB303CDB9DA"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0C\\D01\\seed_0007\\f45_trace_analysis.json",
        "sha256": "BAE48CECF694A11F9E59DD3E3EA4E80D0ED0CB9A1A2C890B794FCD1E152D744B",
        "shard_sha256": "82EEA13F50D174C8922C85E0F075540A27AA9A947B190406EC998F69E3AE743A"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s0K\\D01\\seed_0007\\f45_trace_analysis.json",
        "sha256": "38F89D26D0981916691031BAD4A44AAC4A2B224243F9A7846AACE7C43715888F",
        "shard_sha256": "B3939C4C5C3EE908E290AC8B1F420078DBA28414D95AD86684E4D143586005D6"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1C\\D01\\seed_0007\\f45_trace_analysis.json",
        "sha256": "DD98CBB22D30DF7C7FABE7C596ADA35B6B45CE62D44CF46A08F470828B03E045",
        "shard_sha256": "BF6E6C09EAA2E1DFAAD62DA84434A3E3F58682FFAC4353DEE5011C6557A78A94"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s1K\\D01\\seed_0007\\f45_trace_analysis.json",
        "sha256": "3641A72B137220744D5BAFB07E5451EB47B41484273C7481EE17EF9D09D72C32",
        "shard_sha256": "798DDEFE98CCD84C0CAE6FDC85558D149B01CFA72A1CDE297F86E068E44B9C47"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2C\\D01\\seed_0007\\f45_trace_analysis.json",
        "sha256": "86829EE282FF34A98F30AF4DE423CDD12677F7BD78F302CA0DA93CC236D3CFFE",
        "shard_sha256": "7C3E037975EE7758E706611A4D21CF14025FB48E98F3A2014F9DF877FEB8CE70"
      },
      {
        "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\evaluation\\DEV\\s2K\\D01\\seed_0007\\f45_trace_analysis.json",
        "sha256": "C45F7586C6C6BED980397BFFD461722F746D9262C39B67FB742CF04DC4D07868",
        "shard_sha256": "30CE7C8D5EF6F87756D49DC11D2291496EB80E0388EDC14C06EA36E6EE2F979D"
      }
    ],
    "causal_claim": false,
    "extra_shadow_forward_batches": 7168,
    "extra_shadow_state_model_evaluations": 327628,
    "games": 1024,
    "sampled_states": 46804,
    "status": "PASS"
  },
  "protocol": "stage_f45_audit_repair_and_ck_pairing_v1",
  "error": null,
  "counts": {
    "pilot_committed_updates": 96,
    "pilot_committed_samples": 196608,
    "formal_committed_updates": 768,
    "formal_committed_samples": 1572864,
    "CAL_committed_games": 2688,
    "DEV_committed_games": 28672
  },
  "stages": {
    "validation_g1": {
      "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\validation_g1.json",
      "sha256": "70293848BCD8F71AA440C03EF3811B6E60CAE3C888189DE3F37E7F1E7C5C63B0",
      "status": "PASS",
      "wall_seconds": 6157.050676345825
    },
    "f44_supplement_numeric_audit": {
      "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\f44_supplement_numeric_audit.json",
      "sha256": "172DBA1FF7734989D21AC003B655D86BBDB23C8E9E26561D3726E2432367D661",
      "status": "PASS",
      "wall_seconds": 53.64801836013794
    },
    "f44_supplement_history_audit": {
      "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\f44_supplement_history_audit.json",
      "sha256": "58AD147352B1D26A7D56708C06A5A8F4A1AF25BE99FAC266D400B535DC0A36B8",
      "status": "PASS",
      "wall_seconds": 1054.526894569397
    },
    "pilot_result": {
      "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\pilot_result.json",
      "sha256": "327BED3DF8D68FF3998236A6D3B1037E775AB398080BC7397C25CC2E02208F23",
      "status": "PASS",
      "wall_seconds": 775.0757431983948
    },
    "cal_result": {
      "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\cal_result.json",
      "sha256": "9DE653D54EAA3CD9715232CCC77880BED74CF12335DB8F2443F8A324089EC333",
      "status": "PASS",
      "wall_seconds": 1388.0790407657623
    },
    "budget": {
      "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\budget.json",
      "sha256": "190A99225443CB97C688228CF33830CA9ECD44F8B848E3C2DC44C37C950302ED",
      "status": "FROZEN",
      "wall_seconds": null
    },
    "formal_result": {
      "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\formal_result.json",
      "sha256": "13845B6E60BE818F6FAFD4329B658C52C6D7578F711BD2106E8C0DDC2BDD7298",
      "status": "PASS",
      "wall_seconds": 6066.647221803665
    },
    "dev_result": {
      "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\dev_result.json",
      "sha256": "E62022286977D1587CEC17946D4FE5A89E9E5C5EFBAC35CAF7A039AAEC0B9210",
      "status": "PASS",
      "wall_seconds": 20611.182192325592
    },
    "validation_g5": {
      "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\validation_g5.json",
      "sha256": "31FACC783DB3D6F3A3740C0D8EC3BC96166A1399F6878C315F60118EE4248A00",
      "status": "PASS",
      "wall_seconds": 7029.467878580093
    },
    "analysis_result": {
      "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\analysis_result.json",
      "sha256": "54080688B02E494FD932BF7D5527650C838913C8B69950D1EAFFED6A3633DF17",
      "status": "PASS",
      "wall_seconds": 1019.1446874141693
    },
    "independent_numeric_audit": {
      "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\independent_numeric_audit.json",
      "sha256": "092AD69E8C901AAE5845A278E7EDD7AFB9C2E76486053FD50F22504C7FADB51F",
      "status": "PASS",
      "wall_seconds": 902.666779756546
    },
    "history_audit": {
      "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f45-audit-repair-ck-pairing\\波多黎各\\runs\\ppo_baseline\\stage_f45_audit_repair_and_ck_pairing\\history_audit.json",
      "sha256": "32E2DB47B88B0B6F39ADE75A8017D1BA9735597998230E09805BA8BAB2D9E9F1",
      "status": "PASS",
      "wall_seconds": 1108.9467947483063
    }
  },
  "branch": "codex/stage-f45-audit-repair-ck-pairing",
  "source_commit": "6be95cb7e7c0d408d81d23db2b3b769d72ae153f",
  "working_tree": "",
  "deadline": "2026-10-20T12:00:00+08:00",
  "T0": 1792345644.605834,
  "prompt": "prompts/88_STAGE_F45_AUDIT_REPAIR_CK_PAIRING_PROMPT.md",
  "recommendation_role": "H",
  "default_model": "F21",
  "candidate_status": "NOT_SELECTED_BY_DESIGN",
  "confirmation_status": "NOT_PLANNED",
  "promotion_status": "NOT_AUTHORIZED",
  "historical_F44_failure_unchanged": true,
  "safe_to_sleep": false
}

F44 supplemental evidence does not rewrite the old failure.
Model/raw assets are local ignored assets, not GitHub backups.
External evidence must prove writer and observer exit. In-flight work is not inferred as zero.

## Exploratory results
{
  "CAL_games": 2688,
  "DEV_games": 28672,
  "absolute": {
    "H": {
      "D01": {
        "first_place_rate": 0.8671875,
        "mean_rank": 1.171875
      },
      "D02": {
        "first_place_rate": 0.9609375,
        "mean_rank": 1.0625
      },
      "D03": {
        "first_place_rate": 0.953125,
        "mean_rank": 1.09375
      },
      "H01": {
        "first_place_rate": 0.40625,
        "mean_rank": 1.9296875
      },
      "H02": {
        "first_place_rate": 0.6484375,
        "mean_rank": 1.71875
      },
      "H03": {
        "first_place_rate": 0.796875,
        "mean_rank": 1.359375
      },
      "M10_S_NEW_QB_HHE": {
        "first_place_rate": 0.671875,
        "mean_rank": 1.484375
      },
      "M11_S_OLD_SLD_HHE": {
        "first_place_rate": 0.625,
        "mean_rank": 1.5078125
      },
      "M12_S_NEW_SLD_HHE": {
        "first_place_rate": 0.59375,
        "mean_rank": 1.5625
      },
      "M13_EXPERT_TRIPLE": {
        "first_place_rate": 0.765625,
        "mean_rank": 1.2578125
      },
      "M1_RRR": {
        "first_place_rate": 1.0,
        "mean_rank": 1.0
      },
      "M2_SSS": {
        "first_place_rate": 0.4296875,
        "mean_rank": 2.09375
      },
      "M3_D0_3": {
        "first_place_rate": 0.9296875,
        "mean_rank": 1.0703125
      },
      "M4_ABC": {
        "first_place_rate": 1.0,
        "mean_rank": 1.0
      },
      "M5_S_OLD_D0_A": {
        "first_place_rate": 0.28125,
        "mean_rank": 1.890625
      },
      "M6_S_NEW_D0_A": {
        "first_place_rate": 0.2109375,
        "mean_rank": 1.8828125
      },
      "M7_S_OLD_SLD_QB": {
        "first_place_rate": 0.5625,
        "mean_rank": 1.6171875
      },
      "M8_S_NEW_SLD_QB": {
        "first_place_rate": 0.578125,
        "mean_rank": 1.53125
      },
      "M9_S_OLD_QB_HHE": {
        "first_place_rate": 0.6875,
        "mean_rank": 1.40625
      },
      "X01": {
        "first_place_rate": 0.8125,
        "mean_rank": 1.2578125
      },
      "X02": {
        "first_place_rate": 0.8828125,
        "mean_rank": 1.140625
      },
      "X03": {
        "first_place_rate": 0.8515625,
        "mean_rank": 1.15625
      },
      "X04": {
        "first_place_rate": 0.8984375,
        "mean_rank": 1.109375
      },
      "X05": {
        "first_place_rate": 0.8125,
        "mean_rank": 1.25
      },
      "X06": {
        "first_place_rate": 0.78125,
        "mean_rank": 1.2578125
      },
      "X07": {
        "first_place_rate": 0.9140625,
        "mean_rank": 1.1171875
      },
      "X08": {
        "first_place_rate": 0.796875,
        "mean_rank": 1.2265625
      },
      "X09": {
        "first_place_rate": 0.8359375,
        "mean_rank": 1.1875
      }
    },
    "P": {
      "D01": {
        "first_place_rate": 0.46875,
        "mean_rank": 1.5859375
      },
      "D02": {
        "first_place_rate": 0.3203125,
        "mean_rank": 2.0859375
      },
      "D03": {
        "first_place_rate": 0.2578125,
        "mean_rank": 2.484375
      },
      "H01": {
        "first_place_rate": 0.140625,
        "mean_rank": 2.5
      },
      "H02": {
        "first_place_rate": 0.125,
        "mean_rank": 2.703125
      },
      "H03": {
        "first_place_rate": 0.140625,
        "mean_rank": 2.8984375
      },
      "M10_S_NEW_QB_HHE": {
        "first_place_rate": 0.53125,
        "mean_rank": 1.6328125
      },
      "M11_S_OLD_SLD_HHE": {
        "first_place_rate": 0.5625,
        "mean_rank": 1.6015625
      },
      "M12_S_NEW_SLD_HHE": {
        "first_place_rate": 0.5078125,
        "mean_rank": 1.703125
      },
      "M13_EXPERT_TRIPLE": {
        "first_place_rate": 0.703125,
        "mean_rank": 1.3515625
      },
      "M1_RRR": {
        "first_place_rate": 1.0,
        "mean_rank": 1.0
      },
      "M2_SSS": {
        "first_place_rate": 0.46875,
        "mean_rank": 1.9765625
      },
      "M3_D0_3": {
        "first_place_rate": 0.90625,
        "mean_rank": 1.1015625
      },
      "M4_ABC": {
        "first_place_rate": 0.9921875,
        "mean_rank": 1.0078125
      },
      "M5_S_OLD_D0_A": {
        "first_place_rate": 0.234375,
        "mean_rank": 1.890625
      },
      "M6_S_NEW_D0_A": {
        "first_place_rate": 0.1875,
        "mean_rank": 1.953125
      },
      "M7_S_OLD_SLD_QB": {
        "first_place_rate": 0.6171875,
        "mean_rank": 1.5234375
      },
      "M8_S_NEW_SLD_QB": {
        "first_place_rate": 0.59375,
        "mean_rank": 1.6015625
      },
      "M9_S_OLD_QB_HHE": {
        "first_place_rate": 0.5546875,
        "mean_rank": 1.5703125
      },
      "X01": {
        "first_place_rate": 0.796875,
        "mean_rank": 1.296875
      },
      "X02": {
        "first_place_rate": 0.78125,
        "mean_rank": 1.2734375
      },
      "X03": {
        "first_place_rate": 0.765625,
        "mean_rank": 1.3125
      },
      "X04": {
        "first_place_rate": 0.828125,
        "mean_rank": 1.2109375
      },
      "X05": {
        "first_place_rate": 0.7109375,
        "mean_rank": 1.3828125
      },
      "X06": {
        "first_place_rate": 0.7421875,
        "mean_rank": 1.359375
      },
      "X07": {
        "first_place_rate": 0.84375,
        "mean_rank": 1.2265625
      },
      "X08": {
        "first_place_rate": 0.6640625,
        "mean_rank": 1.4296875
      },
      "X09": {
        "first_place_rate": 0.7890625,
        "mean_rank": 1.3046875
      }
    },
    "s0C": {
      "D01": {
        "first_place_rate": 0.9453125,
        "mean_rank": 1.0546875
      },
      "D02": {
        "first_place_rate": 0.984375,
        "mean_rank": 1.015625
      },
      "D03": {
        "first_place_rate": 0.953125,
        "mean_rank": 1.0859375
      },
      "H01": {
        "first_place_rate": 0.609375,
        "mean_rank": 1.5234375
      },
      "H02": {
        "first_place_rate": 0.796875,
        "mean_rank": 1.359375
      },
      "H03": {
        "first_place_rate": 0.8984375,
        "mean_rank": 1.171875
      },
      "M10_S_NEW_QB_HHE": {
        "first_place_rate": 0.7421875,
        "mean_rank": 1.34375
      },
      "M11_S_OLD_SLD_HHE": {
        "first_place_rate": 0.6640625,
        "mean_rank": 1.4296875
      },
      "M12_S_NEW_SLD_HHE": {
        "first_place_rate": 0.6953125,
        "mean_rank": 1.4296875
      },
      "M13_EXPERT_TRIPLE": {
        "first_place_rate": 0.6953125,
        "mean_rank": 1.34375
      },
      "M1_RRR": {
        "first_place_rate": 1.0,
        "mean_rank": 1.0
      },
      "M2_SSS": {
        "first_place_rate": 0.5078125,
        "mean_rank": 1.828125
      },
      "M3_D0_3": {
        "first_place_rate": 0.9609375,
        "mean_rank": 1.046875
      },
      "M4_ABC": {
        "first_place_rate": 1.0,
        "mean_rank": 1.0
      },
      "M5_S_OLD_D0_A": {
        "first_place_rate": 0.4140625,
        "mean_rank": 1.671875
      },
      "M6_S_NEW_D0_A": {
        "first_place_rate": 0.359375,
        "mean_rank": 1.7421875
      },
      "M7_S_OLD_SLD_QB": {
        "first_place_rate": 0.7421875,
        "mean_rank": 1.359375
      },
      "M8_S_NEW_SLD_QB": {
        "first_place_rate": 0.71875,
        "mean_rank": 1.3828125
      },
      "M9_S_OLD_QB_HHE": {
        "first_place_rate": 0.703125,
        "mean_rank": 1.3984375
      },
      "X01": {
        "first_place_rate": 0.640625,
        "mean_rank": 1.4921875
      },
      "X02": {
        "first_place_rate": 0.9296875,
        "mean_rank": 1.0859375
      },
      "X03": {
        "first_place_rate": 0.7890625,
        "mean_rank": 1.265625
      },
      "X04": {
        "first_place_rate": 0.8671875,
        "mean_rank": 1.15625
      },
      "X05": {
        "first_place_rate": 0.6953125,
        "mean_rank": 1.390625
      },
      "X06": {
        "first_place_rate": 0.796875,
        "mean_rank": 1.2578125
      },
      "X07": {
        "first_place_rate": 0.875,
        "mean_rank": 1.1484375
      },
      "X08": {
        "first_place_rate": 0.6875,
        "mean_rank": 1.3828125
      },
      "X09": {
        "first_place_rate": 0.84375,
        "mean_rank": 1.1953125
      }
    },
    "s0K": {
      "D01": {
        "first_place_rate": 0.96875,
        "mean_rank": 1.03125
      },
      "D02": {
        "first_place_rate": 0.96875,
        "mean_rank": 1.0625
      },
      "D03": {
        "first_place_rate": 0.921875,
        "mean_rank": 1.0859375
      },
      "H01": {
        "first_place_rate": 0.4375,
        "mean_rank": 1.8125
      },
      "H02": {
        "first_place_rate": 0.609375,
        "mean_rank": 1.71875
      },
      "H03": {
        "first_place_rate": 0.7265625,
        "mean_rank": 1.4609375
      },
      "M10_S_NEW_QB_HHE": {
        "first_place_rate": 0.6484375,
        "mean_rank": 1.4453125
      },
      "M11_S_OLD_SLD_HHE": {
        "first_place_rate": 0.65625,
        "mean_rank": 1.4765625
      },
      "M12_S_NEW_SLD_HHE": {
        "first_place_rate": 0.6171875,
        "mean_rank": 1.5546875
      },
      "M13_EXPERT_TRIPLE": {
        "first_place_rate": 0.71875,
        "mean_rank": 1.3203125
      },
      "M1_RRR": {
        "first_place_rate": 1.0,
        "mean_rank": 1.0
      },
      "M2_SSS": {
        "first_place_rate": 0.515625,
        "mean_rank": 1.796875
      },
      "M3_D0_3": {
        "first_place_rate": 0.953125,
        "mean_rank": 1.0546875
      },
      "M4_ABC": {
        "first_place_rate": 1.0,
        "mean_rank": 1.0
      },
      "M5_S_OLD_D0_A": {
        "first_place_rate": 0.2890625,
        "mean_rank": 1.8828125
      },
      "M6_S_NEW_D0_A": {
        "first_place_rate": 0.25,
        "mean_rank": 1.8203125
      },
      "M7_S_OLD_SLD_QB": {
        "first_place_rate": 0.5859375,
        "mean_rank": 1.515625
      },
      "M8_S_NEW_SLD_QB": {
        "first_place_rate": 0.5390625,
        "mean_rank": 1.625
      },
      "M9_S_OLD_QB_HHE": {
        "first_place_rate": 0.65625,
        "mean_rank": 1.4296875
      },
      "X01": {
        "first_place_rate": 0.6640625,
        "mean_rank": 1.484375
      },
      "X02": {
        "first_place_rate": 0.8828125,
        "mean_rank": 1.171875
      },
      "X03": {
        "first_place_rate": 0.8046875,
        "mean_rank": 1.2265625
      },
      "X04": {
        "first_place_rate": 0.8046875,
        "mean_rank": 1.2421875
      },
      "X05": {
        "first_place_rate": 0.7734375,
        "mean_rank": 1.3125
      },
      "X06": {
        "first_place_rate": 0.796875,
        "mean_rank": 1.2265625
      },
      "X07": {
        "first_place_rate": 0.8828125,
        "mean_rank": 1.1328125
      },
      "X08": {
        "first_place_rate": 0.6953125,
        "mean_rank": 1.3515625
      },
      "X09": {
        "first_place_rate": 0.7890625,
        "mean_rank": 1.265625
      }
    },
    "s1C": {
      "D01": {
        "first_place_rate": 0.875,
        "mean_rank": 1.1484375
      },
      "D02": {
        "first_place_rate": 0.9765625,
        "mean_rank": 1.046875
      },
      "D03": {
        "first_place_rate": 0.9609375,
        "mean_rank": 1.0625
      },
      "H01": {
        "first_place_rate": 0.4375,
        "mean_rank": 1.8515625
      },
      "H02": {
        "first_place_rate": 0.8046875,
        "mean_rank": 1.390625
      },
      "H03": {
        "first_place_rate": 0.796875,
        "mean_rank": 1.3203125
      },
      "M10_S_NEW_QB_HHE": {
        "first_place_rate": 0.734375,
        "mean_rank": 1.390625
      },
      "M11_S_OLD_SLD_HHE": {
        "first_place_rate": 0.6484375,
        "mean_rank": 1.484375
      },
      "M12_S_NEW_SLD_HHE": {
        "first_place_rate": 0.734375,
        "mean_rank": 1.375
      },
      "M13_EXPERT_TRIPLE": {
        "first_place_rate": 0.734375,
        "mean_rank": 1.2890625
      },
      "M1_RRR": {
        "first_place_rate": 1.0,
        "mean_rank": 1.0
      },
      "M2_SSS": {
        "first_place_rate": 0.5,
        "mean_rank": 1.890625
      },
      "M3_D0_3": {
        "first_place_rate": 0.8671875,
        "mean_rank": 1.140625
      },
      "M4_ABC": {
        "first_place_rate": 1.0,
        "mean_rank": 1.0
      },
      "M5_S_OLD_D0_A": {
        "first_place_rate": 0.3515625,
        "mean_rank": 1.7578125
      },
      "M6_S_NEW_D0_A": {
        "first_place_rate": 0.375,
        "mean_rank": 1.6875
      },
      "M7_S_OLD_SLD_QB": {
        "first_place_rate": 0.6484375,
        "mean_rank": 1.5234375
      },
      "M8_S_NEW_SLD_QB": {
        "first_place_rate": 0.671875,
        "mean_rank": 1.4765625
      },
      "M9_S_OLD_QB_HHE": {
        "first_place_rate": 0.6796875,
        "mean_rank": 1.421875
      },
      "X01": {
        "first_place_rate": 0.7265625,
        "mean_rank": 1.390625
      },
      "X02": {
        "first_place_rate": 0.84375,
        "mean_rank": 1.234375
      },
      "X03": {
        "first_place_rate": 0.7734375,
        "mean_rank": 1.2734375
      },
      "X04": {
        "first_place_rate": 0.828125,
        "mean_rank": 1.2109375
      },
      "X05": {
        "first_place_rate": 0.7578125,
        "mean_rank": 1.3359375
      },
      "X06": {
        "first_place_rate": 0.75,
        "mean_rank": 1.328125
      },
      "X07": {
        "first_place_rate": 0.90625,
        "mean_rank": 1.1328125
      },
      "X08": {
        "first_place_rate": 0.6953125,
        "mean_rank": 1.3671875
      },
      "X09": {
        "first_place_rate": 0.8359375,
        "mean_rank": 1.2109375
      }
    },
    "s1K": {
      "D01": {
        "first_place_rate": 0.8671875,
        "mean_rank": 1.1484375
      },
      "D02": {
        "first_place_rate": 0.9765625,
        "mean_rank": 1.03125
      },
      "D03": {
        "first_place_rate": 0.953125,
        "mean_rank": 1.0859375
      },
      "H01": {
        "first_place_rate": 0.53125,
        "mean_rank": 1.7578125
      },
      "H02": {
        "first_place_rate": 0.7265625,
        "mean_rank": 1.515625
      },
      "H03": {
        "first_place_rate": 0.8671875,
        "mean_rank": 1.203125
      },
      "M10_S_NEW_QB_HHE": {
        "first_place_rate": 0.625,
        "mean_rank": 1.5078125
      },
      "M11_S_OLD_SLD_HHE": {
        "first_place_rate": 0.640625,
        "mean_rank": 1.5234375
      },
      "M12_S_NEW_SLD_HHE": {
        "first_place_rate": 0.6484375,
        "mean_rank": 1.5234375
      },
      "M13_EXPERT_TRIPLE": {
        "first_place_rate": 0.734375,
        "mean_rank": 1.2890625
      },
      "M1_RRR": {
        "first_place_rate": 1.0,
        "mean_rank": 1.0
      },
      "M2_SSS": {
        "first_place_rate": 0.46875,
        "mean_rank": 1.90625
      },
      "M3_D0_3": {
        "first_place_rate": 0.9609375,
        "mean_rank": 1.0390625
      },
      "M4_ABC": {
        "first_place_rate": 1.0,
        "mean_rank": 1.0
      },
      "M5_S_OLD_D0_A": {
        "first_place_rate": 0.234375,
        "mean_rank": 1.90625
      },
      "M6_S_NEW_D0_A": {
        "first_place_rate": 0.2265625,
        "mean_rank": 1.9140625
      },
      "M7_S_OLD_SLD_QB": {
        "first_place_rate": 0.5703125,
        "mean_rank": 1.578125
      },
      "M8_S_NEW_SLD_QB": {
        "first_place_rate": 0.640625,
        "mean_rank": 1.5390625
      },
      "M9_S_OLD_QB_HHE": {
        "first_place_rate": 0.609375,
        "mean_rank": 1.5390625
      },
      "X01": {
        "first_place_rate": 0.6796875,
        "mean_rank": 1.4453125
      },
      "X02": {
        "first_place_rate": 0.859375,
        "mean_rank": 1.1796875
      },
      "X03": {
        "first_place_rate": 0.828125,
        "mean_rank": 1.21875
      },
      "X04": {
        "first_place_rate": 0.8515625,
        "mean_rank": 1.1953125
      },
      "X05": {
        "first_place_rate": 0.7890625,
        "mean_rank": 1.2578125
      },
      "X06": {
        "first_place_rate": 0.8046875,
        "mean_rank": 1.2265625
      },
      "X07": {
        "first_place_rate": 0.8671875,
        "mean_rank": 1.203125
      },
      "X08": {
        "first_place_rate": 0.734375,
        "mean_rank": 1.3515625
      },
      "X09": {
        "first_place_rate": 0.7890625,
        "mean_rank": 1.234375
      }
    },
    "s2C": {
      "D01": {
        "first_place_rate": 0.9609375,
        "mean_rank": 1.0546875
      },
      "D02": {
        "first_place_rate": 0.96875,
        "mean_rank": 1.046875
      },
      "D03": {
        "first_place_rate": 0.921875,
        "mean_rank": 1.15625
      },
      "H01": {
        "first_place_rate": 0.328125,
        "mean_rank": 2.109375
      },
      "H02": {
        "first_place_rate": 0.59375,
        "mean_rank": 1.8828125
      },
      "H03": {
        "first_place_rate": 0.6953125,
        "mean_rank": 1.6328125
      },
      "M10_S_NEW_QB_HHE": {
        "first_place_rate": 0.5703125,
        "mean_rank": 1.5859375
      },
      "M11_S_OLD_SLD_HHE": {
        "first_place_rate": 0.5703125,
        "mean_rank": 1.6171875
      },
      "M12_S_NEW_SLD_HHE": {
        "first_place_rate": 0.5859375,
        "mean_rank": 1.5703125
      },
      "M13_EXPERT_TRIPLE": {
        "first_place_rate": 0.78125,
        "mean_rank": 1.2734375
      },
      "M1_RRR": {
        "first_place_rate": 1.0,
        "mean_rank": 1.0
      },
      "M2_SSS": {
        "first_place_rate": 0.5703125,
        "mean_rank": 1.75
      },
      "M3_D0_3": {
        "first_place_rate": 0.9375,
        "mean_rank": 1.0703125
      },
      "M4_ABC": {
        "first_place_rate": 1.0,
        "mean_rank": 1.0
      },
      "M5_S_OLD_D0_A": {
        "first_place_rate": 0.3359375,
        "mean_rank": 1.84375
      },
      "M6_S_NEW_D0_A": {
        "first_place_rate": 0.2734375,
        "mean_rank": 1.875
      },
      "M7_S_OLD_SLD_QB": {
        "first_place_rate": 0.640625,
        "mean_rank": 1.515625
      },
      "M8_S_NEW_SLD_QB": {
        "first_place_rate": 0.625,
        "mean_rank": 1.515625
      },
      "M9_S_OLD_QB_HHE": {
        "first_place_rate": 0.6796875,
        "mean_rank": 1.40625
      },
      "X01": {
        "first_place_rate": 0.75,
        "mean_rank": 1.2890625
      },
      "X02": {
        "first_place_rate": 0.8046875,
        "mean_rank": 1.2421875
      },
      "X03": {
        "first_place_rate": 0.78125,
        "mean_rank": 1.2578125
      },
      "X04": {
        "first_place_rate": 0.859375,
        "mean_rank": 1.15625
      },
      "X05": {
        "first_place_rate": 0.7734375,
        "mean_rank": 1.25
      },
      "X06": {
        "first_place_rate": 0.7578125,
        "mean_rank": 1.2890625
      },
      "X07": {
        "first_place_rate": 0.921875,
        "mean_rank": 1.0859375
      },
      "X08": {
        "first_place_rate": 0.71875,
        "mean_rank": 1.328125
      },
      "X09": {
        "first_place_rate": 0.8203125,
        "mean_rank": 1.203125
      }
    },
    "s2K": {
      "D01": {
        "first_place_rate": 0.921875,
        "mean_rank": 1.078125
      },
      "D02": {
        "first_place_rate": 0.984375,
        "mean_rank": 1.0234375
      },
      "D03": {
        "first_place_rate": 0.96875,
        "mean_rank": 1.046875
      },
      "H01": {
        "first_place_rate": 0.5625,
        "mean_rank": 1.59375
      },
      "H02": {
        "first_place_rate": 0.8203125,
        "mean_rank": 1.3984375
      },
      "H03": {
        "first_place_rate": 0.875,
        "mean_rank": 1.1640625
      },
      "M10_S_NEW_QB_HHE": {
        "first_place_rate": 0.6328125,
        "mean_rank": 1.5
      },
      "M11_S_OLD_SLD_HHE": {
        "first_place_rate": 0.6484375,
        "mean_rank": 1.5078125
      },
      "M12_S_NEW_SLD_HHE": {
        "first_place_rate": 0.6640625,
        "mean_rank": 1.5078125
      },
      "M13_EXPERT_TRIPLE": {
        "first_place_rate": 0.765625,
        "mean_rank": 1.28125
      },
      "M1_RRR": {
        "first_place_rate": 1.0,
        "mean_rank": 1.0
      },
      "M2_SSS": {
        "first_place_rate": 0.4765625,
        "mean_rank": 1.8828125
      },
      "M3_D0_3": {
        "first_place_rate": 0.8671875,
        "mean_rank": 1.15625
      },
      "M4_ABC": {
        "first_place_rate": 1.0,
        "mean_rank": 1.0
      },
      "M5_S_OLD_D0_A": {
        "first_place_rate": 0.28125,
        "mean_rank": 1.8671875
      },
      "M6_S_NEW_D0_A": {
        "first_place_rate": 0.2265625,
        "mean_rank": 1.9375
      },
      "M7_S_OLD_SLD_QB": {
        "first_place_rate": 0.609375,
        "mean_rank": 1.6015625
      },
      "M8_S_NEW_SLD_QB": {
        "first_place_rate": 0.625,
        "mean_rank": 1.5546875
      },
      "M9_S_OLD_QB_HHE": {
        "first_place_rate": 0.59375,
        "mean_rank": 1.4921875
      },
      "X01": {
        "first_place_rate": 0.6953125,
        "mean_rank": 1.421875
      },
      "X02": {
        "first_place_rate": 0.8671875,
        "mean_rank": 1.1875
      },
      "X03": {
        "first_place_rate": 0.7734375,
        "mean_rank": 1.2890625
      },
      "X04": {
        "first_place_rate": 0.8046875,
        "mean_rank": 1.2421875
      },
      "X05": {
        "first_place_rate": 0.796875,
        "mean_rank": 1.2578125
      },
      "X06": {
        "first_place_rate": 0.8125,
        "mean_rank": 1.2265625
      },
      "X07": {
        "first_place_rate": 0.9140625,
        "mean_rank": 1.1171875
      },
      "X08": {
        "first_place_rate": 0.75,
        "mean_rank": 1.2734375
      },
      "X09": {
        "first_place_rate": 0.8046875,
        "mean_rank": 1.2109375
      }
    }
  },
  "analysis_scope": "EXPLORATORY_PAIRED_METHOD_COMPARISON",
  "bootstrap_sha256": "757D8CF0A4DFF25113610AC58AFECBC69A72B1D6F025C8E33B8AAD887B44DD13",
  "candidate_status": "NOT_SELECTED_BY_DESIGN",
  "comparisons": {
    "s0C": {
      "H": {
        "all_point_guards": false,
        "family_rank_gain": [
          0.10216346153846154,
          -0.07465277777777778,
          0.1875
        ],
        "first_violations": [
          "M13_EXPERT_TRIPLE",
          "X01",
          "X03",
          "X05",
          "X08"
        ],
        "overall_rank_gain": 0.06361607142857142,
        "point_guards": {
          "families": true,
          "overall": true,
          "table_first": false,
          "table_rank": true
        },
        "rank_violations": [],
        "tables": {
          "D01": {
            "first_gain": 0.078125,
            "rank_gain": 0.1171875
          },
          "D02": {
            "first_gain": 0.0234375,
            "rank_gain": 0.046875
          },
          "D03": {
            "first_gain": 0.0,
            "rank_gain": 0.0078125
          },
          "H01": {
            "first_gain": 0.203125,
            "rank_gain": 0.40625
          },
          "H02": {
            "first_gain": 0.1484375,
            "rank_gain": 0.359375
          },
          "H03": {
            "first_gain": 0.1015625,
            "rank_gain": 0.1875
          },
          "M10_S_NEW_QB_HHE": {
            "first_gain": 0.0703125,
            "rank_gain": 0.140625
          },
          "M11_S_OLD_SLD_HHE": {
            "first_gain": 0.0390625,
            "rank_gain": 0.078125
          },
          "M12_S_NEW_SLD_HHE": {
            "first_gain": 0.1015625,
            "rank_gain": 0.1328125
          },
          "M13_EXPERT_TRIPLE": {
            "first_gain": -0.0703125,
            "rank_gain": -0.0859375
          },
          "M1_RRR": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M2_SSS": {
            "first_gain": 0.078125,
            "rank_gain": 0.265625
          },
          "M3_D0_3": {
            "first_gain": 0.03125,
            "rank_gain": 0.0234375
          },
          "M4_ABC": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M5_S_OLD_D0_A": {
            "first_gain": 0.1328125,
            "rank_gain": 0.21875
          },
          "M6_S_NEW_D0_A": {
            "first_gain": 0.1484375,
            "rank_gain": 0.140625
          },
          "M7_S_OLD_SLD_QB": {
            "first_gain": 0.1796875,
            "rank_gain": 0.2578125
          },
          "M8_S_NEW_SLD_QB": {
            "first_gain": 0.140625,
            "rank_gain": 0.1484375
          },
          "M9_S_OLD_QB_HHE": {
            "first_gain": 0.015625,
            "rank_gain": 0.0078125
          },
          "X01": {
            "first_gain": -0.171875,
            "rank_gain": -0.234375
          },
          "X02": {
            "first_gain": 0.046875,
            "rank_gain": 0.0546875
          },
          "X03": {
            "first_gain": -0.0625,
            "rank_gain": -0.109375
          },
          "X04": {
            "first_gain": -0.03125,
            "rank_gain": -0.046875
          },
          "X05": {
            "first_gain": -0.1171875,
            "rank_gain": -0.140625
          },
          "X06": {
            "first_gain": 0.015625,
            "rank_gain": 0.0
          },
          "X07": {
            "first_gain": -0.0390625,
            "rank_gain": -0.03125
          },
          "X08": {
            "first_gain": -0.109375,
            "rank_gain": -0.15625
          },
          "X09": {
            "first_gain": 0.0078125,
            "rank_gain": -0.0078125
          }
        },
        "worst_table_first": -0.171875,
        "worst_table_rank": -0.234375
      },
      "P": {
        "all_point_guards": false,
        "family_rank_gain": [
          0.14903846153846154,
          0.046875,
          1.1744791666666667
        ],
        "first_violations": [
          "X01"
        ],
        "overall_rank_gain": 0.3359375,
        "point_guards": {
          "families": true,
          "overall": true,
          "table_first": false,
          "table_rank": true
        },
        "rank_violations": [],
        "tables": {
          "D01": {
            "first_gain": 0.4765625,
            "rank_gain": 0.53125
          },
          "D02": {
            "first_gain": 0.6640625,
            "rank_gain": 1.0703125
          },
          "D03": {
            "first_gain": 0.6953125,
            "rank_gain": 1.3984375
          },
          "H01": {
            "first_gain": 0.46875,
            "rank_gain": 0.9765625
          },
          "H02": {
            "first_gain": 0.671875,
            "rank_gain": 1.34375
          },
          "H03": {
            "first_gain": 0.7578125,
            "rank_gain": 1.7265625
          },
          "M10_S_NEW_QB_HHE": {
            "first_gain": 0.2109375,
            "rank_gain": 0.2890625
          },
          "M11_S_OLD_SLD_HHE": {
            "first_gain": 0.1015625,
            "rank_gain": 0.171875
          },
          "M12_S_NEW_SLD_HHE": {
            "first_gain": 0.1875,
            "rank_gain": 0.2734375
          },
          "M13_EXPERT_TRIPLE": {
            "first_gain": -0.0078125,
            "rank_gain": 0.0078125
          },
          "M1_RRR": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M2_SSS": {
            "first_gain": 0.0390625,
            "rank_gain": 0.1484375
          },
          "M3_D0_3": {
            "first_gain": 0.0546875,
            "rank_gain": 0.0546875
          },
          "M4_ABC": {
            "first_gain": 0.0078125,
            "rank_gain": 0.0078125
          },
          "M5_S_OLD_D0_A": {
            "first_gain": 0.1796875,
            "rank_gain": 0.21875
          },
          "M6_S_NEW_D0_A": {
            "first_gain": 0.171875,
            "rank_gain": 0.2109375
          },
          "M7_S_OLD_SLD_QB": {
            "first_gain": 0.125,
            "rank_gain": 0.1640625
          },
          "M8_S_NEW_SLD_QB": {
            "first_gain": 0.125,
            "rank_gain": 0.21875
          },
          "M9_S_OLD_QB_HHE": {
            "first_gain": 0.1484375,
            "rank_gain": 0.171875
          },
          "X01": {
            "first_gain": -0.15625,
            "rank_gain": -0.1953125
          },
          "X02": {
            "first_gain": 0.1484375,
            "rank_gain": 0.1875
          },
          "X03": {
            "first_gain": 0.0234375,
            "rank_gain": 0.046875
          },
          "X04": {
            "first_gain": 0.0390625,
            "rank_gain": 0.0546875
          },
          "X05": {
            "first_gain": -0.015625,
            "rank_gain": -0.0078125
          },
          "X06": {
            "first_gain": 0.0546875,
            "rank_gain": 0.1015625
          },
          "X07": {
            "first_gain": 0.03125,
            "rank_gain": 0.078125
          },
          "X08": {
            "first_gain": 0.0234375,
            "rank_gain": 0.046875
          },
          "X09": {
            "first_gain": 0.0546875,
            "rank_gain": 0.109375
          }
        },
        "worst_table_first": -0.15625,
        "worst_table_rank": -0.1953125
      }
    },
    "s0K": {
      "H": {
        "all_point_guards": false,
        "family_rank_gain": [
          0.029447115384615384,
          -0.07899305555555555,
          0.02734375
        ],
        "first_violations": [
          "X01",
          "X04",
          "X08",
          "H03"
        ],
        "overall_rank_gain": -0.005859375,
        "point_guards": {
          "families": true,
          "overall": false,
          "table_first": false,
          "table_rank": true
        },
        "rank_violations": [],
        "tables": {
          "D01": {
            "first_gain": 0.1015625,
            "rank_gain": 0.140625
          },
          "D02": {
            "first_gain": 0.0078125,
            "rank_gain": 0.0
          },
          "D03": {
            "first_gain": -0.03125,
            "rank_gain": 0.0078125
          },
          "H01": {
            "first_gain": 0.03125,
            "rank_gain": 0.1171875
          },
          "H02": {
            "first_gain": -0.0390625,
            "rank_gain": 0.0
          },
          "H03": {
            "first_gain": -0.0703125,
            "rank_gain": -0.1015625
          },
          "M10_S_NEW_QB_HHE": {
            "first_gain": -0.0234375,
            "rank_gain": 0.0390625
          },
          "M11_S_OLD_SLD_HHE": {
            "first_gain": 0.03125,
            "rank_gain": 0.03125
          },
          "M12_S_NEW_SLD_HHE": {
            "first_gain": 0.0234375,
            "rank_gain": 0.0078125
          },
          "M13_EXPERT_TRIPLE": {
            "first_gain": -0.046875,
            "rank_gain": -0.0625
          },
          "M1_RRR": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M2_SSS": {
            "first_gain": 0.0859375,
            "rank_gain": 0.296875
          },
          "M3_D0_3": {
            "first_gain": 0.0234375,
            "rank_gain": 0.015625
          },
          "M4_ABC": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M5_S_OLD_D0_A": {
            "first_gain": 0.0078125,
            "rank_gain": 0.0078125
          },
          "M6_S_NEW_D0_A": {
            "first_gain": 0.0390625,
            "rank_gain": 0.0625
          },
          "M7_S_OLD_SLD_QB": {
            "first_gain": 0.0234375,
            "rank_gain": 0.1015625
          },
          "M8_S_NEW_SLD_QB": {
            "first_gain": -0.0390625,
            "rank_gain": -0.09375
          },
          "M9_S_OLD_QB_HHE": {
            "first_gain": -0.03125,
            "rank_gain": -0.0234375
          },
          "X01": {
            "first_gain": -0.1484375,
            "rank_gain": -0.2265625
          },
          "X02": {
            "first_gain": 0.0,
            "rank_gain": -0.03125
          },
          "X03": {
            "first_gain": -0.046875,
            "rank_gain": -0.0703125
          },
          "X04": {
            "first_gain": -0.09375,
            "rank_gain": -0.1328125
          },
          "X05": {
            "first_gain": -0.0390625,
            "rank_gain": -0.0625
          },
          "X06": {
            "first_gain": 0.015625,
            "rank_gain": 0.03125
          },
          "X07": {
            "first_gain": -0.03125,
            "rank_gain": -0.015625
          },
          "X08": {
            "first_gain": -0.1015625,
            "rank_gain": -0.125
          },
          "X09": {
            "first_gain": -0.046875,
            "rank_gain": -0.078125
          }
        },
        "worst_table_first": -0.1484375,
        "worst_table_rank": -0.2265625
      },
      "P": {
        "all_point_guards": false,
        "family_rank_gain": [
          0.07632211538461539,
          0.042534722222222224,
          1.0143229166666667
        ],
        "first_violations": [
          "M8_S_NEW_SLD_QB",
          "X01"
        ],
        "overall_rank_gain": 0.26646205357142855,
        "point_guards": {
          "families": true,
          "overall": true,
          "table_first": false,
          "table_rank": true
        },
        "rank_violations": [],
        "tables": {
          "D01": {
            "first_gain": 0.5,
            "rank_gain": 0.5546875
          },
          "D02": {
            "first_gain": 0.6484375,
            "rank_gain": 1.0234375
          },
          "D03": {
            "first_gain": 0.6640625,
            "rank_gain": 1.3984375
          },
          "H01": {
            "first_gain": 0.296875,
            "rank_gain": 0.6875
          },
          "H02": {
            "first_gain": 0.484375,
            "rank_gain": 0.984375
          },
          "H03": {
            "first_gain": 0.5859375,
            "rank_gain": 1.4375
          },
          "M10_S_NEW_QB_HHE": {
            "first_gain": 0.1171875,
            "rank_gain": 0.1875
          },
          "M11_S_OLD_SLD_HHE": {
            "first_gain": 0.09375,
            "rank_gain": 0.125
          },
          "M12_S_NEW_SLD_HHE": {
            "first_gain": 0.109375,
            "rank_gain": 0.1484375
          },
          "M13_EXPERT_TRIPLE": {
            "first_gain": 0.015625,
            "rank_gain": 0.03125
          },
          "M1_RRR": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M2_SSS": {
            "first_gain": 0.046875,
            "rank_gain": 0.1796875
          },
          "M3_D0_3": {
            "first_gain": 0.046875,
            "rank_gain": 0.046875
          },
          "M4_ABC": {
            "first_gain": 0.0078125,
            "rank_gain": 0.0078125
          },
          "M5_S_OLD_D0_A": {
            "first_gain": 0.0546875,
            "rank_gain": 0.0078125
          },
          "M6_S_NEW_D0_A": {
            "first_gain": 0.0625,
            "rank_gain": 0.1328125
          },
          "M7_S_OLD_SLD_QB": {
            "first_gain": -0.03125,
            "rank_gain": 0.0078125
          },
          "M8_S_NEW_SLD_QB": {
            "first_gain": -0.0546875,
            "rank_gain": -0.0234375
          },
          "M9_S_OLD_QB_HHE": {
            "first_gain": 0.1015625,
            "rank_gain": 0.140625
          },
          "X01": {
            "first_gain": -0.1328125,
            "rank_gain": -0.1875
          },
          "X02": {
            "first_gain": 0.1015625,
            "rank_gain": 0.1015625
          },
          "X03": {
            "first_gain": 0.0390625,
            "rank_gain": 0.0859375
          },
          "X04": {
            "first_gain": -0.0234375,
            "rank_gain": -0.03125
          },
          "X05": {
            "first_gain": 0.0625,
            "rank_gain": 0.0703125
          },
          "X06": {
            "first_gain": 0.0546875,
            "rank_gain": 0.1328125
          },
          "X07": {
            "first_gain": 0.0390625,
            "rank_gain": 0.09375
          },
          "X08": {
            "first_gain": 0.03125,
            "rank_gain": 0.078125
          },
          "X09": {
            "first_gain": 0.0,
            "rank_gain": 0.0390625
          }
        },
        "worst_table_first": -0.1328125,
        "worst_table_rank": -0.1875
      }
    },
    "s1C": {
      "H": {
        "all_point_guards": false,
        "family_rank_gain": [
          0.06670673076923077,
          -0.08680555555555555,
          0.0859375
        ],
        "first_violations": [
          "M3_D0_3",
          "X01",
          "X03",
          "X04",
          "X05",
          "X08"
        ],
        "overall_rank_gain": 0.021484375,
        "point_guards": {
          "families": true,
          "overall": false,
          "table_first": false,
          "table_rank": true
        },
        "rank_violations": [],
        "tables": {
          "D01": {
            "first_gain": 0.0078125,
            "rank_gain": 0.0234375
          },
          "D02": {
            "first_gain": 0.015625,
            "rank_gain": 0.015625
          },
          "D03": {
            "first_gain": 0.0078125,
            "rank_gain": 0.03125
          },
          "H01": {
            "first_gain": 0.03125,
            "rank_gain": 0.078125
          },
          "H02": {
            "first_gain": 0.15625,
            "rank_gain": 0.328125
          },
          "H03": {
            "first_gain": 0.0,
            "rank_gain": 0.0390625
          },
          "M10_S_NEW_QB_HHE": {
            "first_gain": 0.0625,
            "rank_gain": 0.09375
          },
          "M11_S_OLD_SLD_HHE": {
            "first_gain": 0.0234375,
            "rank_gain": 0.0234375
          },
          "M12_S_NEW_SLD_HHE": {
            "first_gain": 0.140625,
            "rank_gain": 0.1875
          },
          "M13_EXPERT_TRIPLE": {
            "first_gain": -0.03125,
            "rank_gain": -0.03125
          },
          "M1_RRR": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M2_SSS": {
            "first_gain": 0.0703125,
            "rank_gain": 0.203125
          },
          "M3_D0_3": {
            "first_gain": -0.0625,
            "rank_gain": -0.0703125
          },
          "M4_ABC": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M5_S_OLD_D0_A": {
            "first_gain": 0.0703125,
            "rank_gain": 0.1328125
          },
          "M6_S_NEW_D0_A": {
            "first_gain": 0.1640625,
            "rank_gain": 0.1953125
          },
          "M7_S_OLD_SLD_QB": {
            "first_gain": 0.0859375,
            "rank_gain": 0.09375
          },
          "M8_S_NEW_SLD_QB": {
            "first_gain": 0.09375,
            "rank_gain": 0.0546875
          },
          "M9_S_OLD_QB_HHE": {
            "first_gain": -0.0078125,
            "rank_gain": -0.015625
          },
          "X01": {
            "first_gain": -0.0859375,
            "rank_gain": -0.1328125
          },
          "X02": {
            "first_gain": -0.0390625,
            "rank_gain": -0.09375
          },
          "X03": {
            "first_gain": -0.078125,
            "rank_gain": -0.1171875
          },
          "X04": {
            "first_gain": -0.0703125,
            "rank_gain": -0.1015625
          },
          "X05": {
            "first_gain": -0.0546875,
            "rank_gain": -0.0859375
          },
          "X06": {
            "first_gain": -0.03125,
            "rank_gain": -0.0703125
          },
          "X07": {
            "first_gain": -0.0078125,
            "rank_gain": -0.015625
          },
          "X08": {
            "first_gain": -0.1015625,
            "rank_gain": -0.140625
          },
          "X09": {
            "first_gain": 0.0,
            "rank_gain": -0.0234375
          }
        },
        "worst_table_first": -0.1015625,
        "worst_table_rank": -0.140625
      },
      "P": {
        "all_point_guards": false,
        "family_rank_gain": [
          0.11358173076923077,
          0.034722222222222224,
          1.0729166666666667
        ],
        "first_violations": [
          "X01"
        ],
        "overall_rank_gain": 0.29380580357142855,
        "point_guards": {
          "families": true,
          "overall": true,
          "table_first": false,
          "table_rank": true
        },
        "rank_violations": [],
        "tables": {
          "D01": {
            "first_gain": 0.40625,
            "rank_gain": 0.4375
          },
          "D02": {
            "first_gain": 0.65625,
            "rank_gain": 1.0390625
          },
          "D03": {
            "first_gain": 0.703125,
            "rank_gain": 1.421875
          },
          "H01": {
            "first_gain": 0.296875,
            "rank_gain": 0.6484375
          },
          "H02": {
            "first_gain": 0.6796875,
            "rank_gain": 1.3125
          },
          "H03": {
            "first_gain": 0.65625,
            "rank_gain": 1.578125
          },
          "M10_S_NEW_QB_HHE": {
            "first_gain": 0.203125,
            "rank_gain": 0.2421875
          },
          "M11_S_OLD_SLD_HHE": {
            "first_gain": 0.0859375,
            "rank_gain": 0.1171875
          },
          "M12_S_NEW_SLD_HHE": {
            "first_gain": 0.2265625,
            "rank_gain": 0.328125
          },
          "M13_EXPERT_TRIPLE": {
            "first_gain": 0.03125,
            "rank_gain": 0.0625
          },
          "M1_RRR": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M2_SSS": {
            "first_gain": 0.03125,
            "rank_gain": 0.0859375
          },
          "M3_D0_3": {
            "first_gain": -0.0390625,
            "rank_gain": -0.0390625
          },
          "M4_ABC": {
            "first_gain": 0.0078125,
            "rank_gain": 0.0078125
          },
          "M5_S_OLD_D0_A": {
            "first_gain": 0.1171875,
            "rank_gain": 0.1328125
          },
          "M6_S_NEW_D0_A": {
            "first_gain": 0.1875,
            "rank_gain": 0.265625
          },
          "M7_S_OLD_SLD_QB": {
            "first_gain": 0.03125,
            "rank_gain": 0.0
          },
          "M8_S_NEW_SLD_QB": {
            "first_gain": 0.078125,
            "rank_gain": 0.125
          },
          "M9_S_OLD_QB_HHE": {
            "first_gain": 0.125,
            "rank_gain": 0.1484375
          },
          "X01": {
            "first_gain": -0.0703125,
            "rank_gain": -0.09375
          },
          "X02": {
            "first_gain": 0.0625,
            "rank_gain": 0.0390625
          },
          "X03": {
            "first_gain": 0.0078125,
            "rank_gain": 0.0390625
          },
          "X04": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "X05": {
            "first_gain": 0.046875,
            "rank_gain": 0.046875
          },
          "X06": {
            "first_gain": 0.0078125,
            "rank_gain": 0.03125
          },
          "X07": {
            "first_gain": 0.0625,
            "rank_gain": 0.09375
          },
          "X08": {
            "first_gain": 0.03125,
            "rank_gain": 0.0625
          },
          "X09": {
            "first_gain": 0.046875,
            "rank_gain": 0.09375
          }
        },
        "worst_table_first": -0.0703125,
        "worst_table_rank": -0.09375
      }
    },
    "s1K": {
      "H": {
        "all_point_guards": false,
        "family_rank_gain": [
          0.0030048076923076925,
          -0.06770833333333333,
          0.09895833333333333
        ],
        "first_violations": [
          "M9_S_OLD_QB_HHE",
          "X01",
          "X08"
        ],
        "overall_rank_gain": 0.0008370535714285714,
        "point_guards": {
          "families": true,
          "overall": false,
          "table_first": false,
          "table_rank": true
        },
        "rank_violations": [],
        "tables": {
          "D01": {
            "first_gain": 0.0,
            "rank_gain": 0.0234375
          },
          "D02": {
            "first_gain": 0.015625,
            "rank_gain": 0.03125
          },
          "D03": {
            "first_gain": 0.0,
            "rank_gain": 0.0078125
          },
          "H01": {
            "first_gain": 0.125,
            "rank_gain": 0.171875
          },
          "H02": {
            "first_gain": 0.078125,
            "rank_gain": 0.203125
          },
          "H03": {
            "first_gain": 0.0703125,
            "rank_gain": 0.15625
          },
          "M10_S_NEW_QB_HHE": {
            "first_gain": -0.046875,
            "rank_gain": -0.0234375
          },
          "M11_S_OLD_SLD_HHE": {
            "first_gain": 0.015625,
            "rank_gain": -0.015625
          },
          "M12_S_NEW_SLD_HHE": {
            "first_gain": 0.0546875,
            "rank_gain": 0.0390625
          },
          "M13_EXPERT_TRIPLE": {
            "first_gain": -0.03125,
            "rank_gain": -0.03125
          },
          "M1_RRR": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M2_SSS": {
            "first_gain": 0.0390625,
            "rank_gain": 0.1875
          },
          "M3_D0_3": {
            "first_gain": 0.03125,
            "rank_gain": 0.03125
          },
          "M4_ABC": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M5_S_OLD_D0_A": {
            "first_gain": -0.046875,
            "rank_gain": -0.015625
          },
          "M6_S_NEW_D0_A": {
            "first_gain": 0.015625,
            "rank_gain": -0.03125
          },
          "M7_S_OLD_SLD_QB": {
            "first_gain": 0.0078125,
            "rank_gain": 0.0390625
          },
          "M8_S_NEW_SLD_QB": {
            "first_gain": 0.0625,
            "rank_gain": -0.0078125
          },
          "M9_S_OLD_QB_HHE": {
            "first_gain": -0.078125,
            "rank_gain": -0.1328125
          },
          "X01": {
            "first_gain": -0.1328125,
            "rank_gain": -0.1875
          },
          "X02": {
            "first_gain": -0.0234375,
            "rank_gain": -0.0390625
          },
          "X03": {
            "first_gain": -0.0234375,
            "rank_gain": -0.0625
          },
          "X04": {
            "first_gain": -0.046875,
            "rank_gain": -0.0859375
          },
          "X05": {
            "first_gain": -0.0234375,
            "rank_gain": -0.0078125
          },
          "X06": {
            "first_gain": 0.0234375,
            "rank_gain": 0.03125
          },
          "X07": {
            "first_gain": -0.046875,
            "rank_gain": -0.0859375
          },
          "X08": {
            "first_gain": -0.0625,
            "rank_gain": -0.125
          },
          "X09": {
            "first_gain": -0.046875,
            "rank_gain": -0.046875
          }
        },
        "worst_table_first": -0.1328125,
        "worst_table_rank": -0.1875
      },
      "P": {
        "all_point_guards": false,
        "family_rank_gain": [
          0.049879807692307696,
          0.05381944444444445,
          1.0859375
        ],
        "first_violations": [
          "X01"
        ],
        "overall_rank_gain": 0.27315848214285715,
        "point_guards": {
          "families": true,
          "overall": true,
          "table_first": false,
          "table_rank": true
        },
        "rank_violations": [],
        "tables": {
          "D01": {
            "first_gain": 0.3984375,
            "rank_gain": 0.4375
          },
          "D02": {
            "first_gain": 0.65625,
            "rank_gain": 1.0546875
          },
          "D03": {
            "first_gain": 0.6953125,
            "rank_gain": 1.3984375
          },
          "H01": {
            "first_gain": 0.390625,
            "rank_gain": 0.7421875
          },
          "H02": {
            "first_gain": 0.6015625,
            "rank_gain": 1.1875
          },
          "H03": {
            "first_gain": 0.7265625,
            "rank_gain": 1.6953125
          },
          "M10_S_NEW_QB_HHE": {
            "first_gain": 0.09375,
            "rank_gain": 0.125
          },
          "M11_S_OLD_SLD_HHE": {
            "first_gain": 0.078125,
            "rank_gain": 0.078125
          },
          "M12_S_NEW_SLD_HHE": {
            "first_gain": 0.140625,
            "rank_gain": 0.1796875
          },
          "M13_EXPERT_TRIPLE": {
            "first_gain": 0.03125,
            "rank_gain": 0.0625
          },
          "M1_RRR": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M2_SSS": {
            "first_gain": 0.0,
            "rank_gain": 0.0703125
          },
          "M3_D0_3": {
            "first_gain": 0.0546875,
            "rank_gain": 0.0625
          },
          "M4_ABC": {
            "first_gain": 0.0078125,
            "rank_gain": 0.0078125
          },
          "M5_S_OLD_D0_A": {
            "first_gain": 0.0,
            "rank_gain": -0.015625
          },
          "M6_S_NEW_D0_A": {
            "first_gain": 0.0390625,
            "rank_gain": 0.0390625
          },
          "M7_S_OLD_SLD_QB": {
            "first_gain": -0.046875,
            "rank_gain": -0.0546875
          },
          "M8_S_NEW_SLD_QB": {
            "first_gain": 0.046875,
            "rank_gain": 0.0625
          },
          "M9_S_OLD_QB_HHE": {
            "first_gain": 0.0546875,
            "rank_gain": 0.03125
          },
          "X01": {
            "first_gain": -0.1171875,
            "rank_gain": -0.1484375
          },
          "X02": {
            "first_gain": 0.078125,
            "rank_gain": 0.09375
          },
          "X03": {
            "first_gain": 0.0625,
            "rank_gain": 0.09375
          },
          "X04": {
            "first_gain": 0.0234375,
            "rank_gain": 0.015625
          },
          "X05": {
            "first_gain": 0.078125,
            "rank_gain": 0.125
          },
          "X06": {
            "first_gain": 0.0625,
            "rank_gain": 0.1328125
          },
          "X07": {
            "first_gain": 0.0234375,
            "rank_gain": 0.0234375
          },
          "X08": {
            "first_gain": 0.0703125,
            "rank_gain": 0.078125
          },
          "X09": {
            "first_gain": 0.0,
            "rank_gain": 0.0703125
          }
        },
        "worst_table_first": -0.1171875,
        "worst_table_rank": -0.1484375
      }
    },
    "s2C": {
      "H": {
        "all_point_guards": false,
        "family_rank_gain": [
          0.021634615384615384,
          -0.044270833333333336,
          -0.09114583333333333
        ],
        "first_violations": [
          "M10_S_NEW_QB_HHE",
          "M11_S_OLD_SLD_HHE",
          "X01",
          "X02",
          "X03",
          "X08",
          "H01",
          "H02",
          "H03"
        ],
        "overall_rank_gain": -0.023716517857142856,
        "point_guards": {
          "families": true,
          "overall": false,
          "table_first": false,
          "table_rank": false
        },
        "rank_violations": [
          "H03"
        ],
        "tables": {
          "D01": {
            "first_gain": 0.09375,
            "rank_gain": 0.1171875
          },
          "D02": {
            "first_gain": 0.0078125,
            "rank_gain": 0.015625
          },
          "D03": {
            "first_gain": -0.03125,
            "rank_gain": -0.0625
          },
          "H01": {
            "first_gain": -0.078125,
            "rank_gain": -0.1796875
          },
          "H02": {
            "first_gain": -0.0546875,
            "rank_gain": -0.1640625
          },
          "H03": {
            "first_gain": -0.1015625,
            "rank_gain": -0.2734375
          },
          "M10_S_NEW_QB_HHE": {
            "first_gain": -0.1015625,
            "rank_gain": -0.1015625
          },
          "M11_S_OLD_SLD_HHE": {
            "first_gain": -0.0546875,
            "rank_gain": -0.109375
          },
          "M12_S_NEW_SLD_HHE": {
            "first_gain": -0.0078125,
            "rank_gain": -0.0078125
          },
          "M13_EXPERT_TRIPLE": {
            "first_gain": 0.015625,
            "rank_gain": -0.015625
          },
          "M1_RRR": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M2_SSS": {
            "first_gain": 0.140625,
            "rank_gain": 0.34375
          },
          "M3_D0_3": {
            "first_gain": 0.0078125,
            "rank_gain": 0.0
          },
          "M4_ABC": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M5_S_OLD_D0_A": {
            "first_gain": 0.0546875,
            "rank_gain": 0.046875
          },
          "M6_S_NEW_D0_A": {
            "first_gain": 0.0625,
            "rank_gain": 0.0078125
          },
          "M7_S_OLD_SLD_QB": {
            "first_gain": 0.078125,
            "rank_gain": 0.1015625
          },
          "M8_S_NEW_SLD_QB": {
            "first_gain": 0.046875,
            "rank_gain": 0.015625
          },
          "M9_S_OLD_QB_HHE": {
            "first_gain": -0.0078125,
            "rank_gain": 0.0
          },
          "X01": {
            "first_gain": -0.0625,
            "rank_gain": -0.03125
          },
          "X02": {
            "first_gain": -0.078125,
            "rank_gain": -0.1015625
          },
          "X03": {
            "first_gain": -0.0703125,
            "rank_gain": -0.1015625
          },
          "X04": {
            "first_gain": -0.0390625,
            "rank_gain": -0.046875
          },
          "X05": {
            "first_gain": -0.0390625,
            "rank_gain": 0.0
          },
          "X06": {
            "first_gain": -0.0234375,
            "rank_gain": -0.03125
          },
          "X07": {
            "first_gain": 0.0078125,
            "rank_gain": 0.03125
          },
          "X08": {
            "first_gain": -0.078125,
            "rank_gain": -0.1015625
          },
          "X09": {
            "first_gain": -0.015625,
            "rank_gain": -0.015625
          }
        },
        "worst_table_first": -0.1015625,
        "worst_table_rank": -0.2734375
      },
      "P": {
        "all_point_guards": true,
        "family_rank_gain": [
          0.06850961538461539,
          0.07725694444444445,
          0.8958333333333334
        ],
        "first_violations": [],
        "overall_rank_gain": 0.24860491071428573,
        "point_guards": {
          "families": true,
          "overall": true,
          "table_first": true,
          "table_rank": true
        },
        "rank_violations": [],
        "tables": {
          "D01": {
            "first_gain": 0.4921875,
            "rank_gain": 0.53125
          },
          "D02": {
            "first_gain": 0.6484375,
            "rank_gain": 1.0390625
          },
          "D03": {
            "first_gain": 0.6640625,
            "rank_gain": 1.328125
          },
          "H01": {
            "first_gain": 0.1875,
            "rank_gain": 0.390625
          },
          "H02": {
            "first_gain": 0.46875,
            "rank_gain": 0.8203125
          },
          "H03": {
            "first_gain": 0.5546875,
            "rank_gain": 1.265625
          },
          "M10_S_NEW_QB_HHE": {
            "first_gain": 0.0390625,
            "rank_gain": 0.046875
          },
          "M11_S_OLD_SLD_HHE": {
            "first_gain": 0.0078125,
            "rank_gain": -0.015625
          },
          "M12_S_NEW_SLD_HHE": {
            "first_gain": 0.078125,
            "rank_gain": 0.1328125
          },
          "M13_EXPERT_TRIPLE": {
            "first_gain": 0.078125,
            "rank_gain": 0.078125
          },
          "M1_RRR": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M2_SSS": {
            "first_gain": 0.1015625,
            "rank_gain": 0.2265625
          },
          "M3_D0_3": {
            "first_gain": 0.03125,
            "rank_gain": 0.03125
          },
          "M4_ABC": {
            "first_gain": 0.0078125,
            "rank_gain": 0.0078125
          },
          "M5_S_OLD_D0_A": {
            "first_gain": 0.1015625,
            "rank_gain": 0.046875
          },
          "M6_S_NEW_D0_A": {
            "first_gain": 0.0859375,
            "rank_gain": 0.078125
          },
          "M7_S_OLD_SLD_QB": {
            "first_gain": 0.0234375,
            "rank_gain": 0.0078125
          },
          "M8_S_NEW_SLD_QB": {
            "first_gain": 0.03125,
            "rank_gain": 0.0859375
          },
          "M9_S_OLD_QB_HHE": {
            "first_gain": 0.125,
            "rank_gain": 0.1640625
          },
          "X01": {
            "first_gain": -0.046875,
            "rank_gain": 0.0078125
          },
          "X02": {
            "first_gain": 0.0234375,
            "rank_gain": 0.03125
          },
          "X03": {
            "first_gain": 0.015625,
            "rank_gain": 0.0546875
          },
          "X04": {
            "first_gain": 0.03125,
            "rank_gain": 0.0546875
          },
          "X05": {
            "first_gain": 0.0625,
            "rank_gain": 0.1328125
          },
          "X06": {
            "first_gain": 0.015625,
            "rank_gain": 0.0703125
          },
          "X07": {
            "first_gain": 0.078125,
            "rank_gain": 0.140625
          },
          "X08": {
            "first_gain": 0.0546875,
            "rank_gain": 0.1015625
          },
          "X09": {
            "first_gain": 0.03125,
            "rank_gain": 0.1015625
          }
        },
        "worst_table_first": -0.046875,
        "worst_table_rank": -0.015625
      }
    },
    "s2K": {
      "H": {
        "all_point_guards": false,
        "family_rank_gain": [
          0.001201923076923077,
          -0.058159722222222224,
          0.171875
        ],
        "first_violations": [
          "M3_D0_3",
          "M9_S_OLD_QB_HHE",
          "X01",
          "X03",
          "X04"
        ],
        "overall_rank_gain": 0.018694196428571428,
        "point_guards": {
          "families": true,
          "overall": false,
          "table_first": false,
          "table_rank": true
        },
        "rank_violations": [],
        "tables": {
          "D01": {
            "first_gain": 0.0546875,
            "rank_gain": 0.09375
          },
          "D02": {
            "first_gain": 0.0234375,
            "rank_gain": 0.0390625
          },
          "D03": {
            "first_gain": 0.015625,
            "rank_gain": 0.046875
          },
          "H01": {
            "first_gain": 0.15625,
            "rank_gain": 0.3359375
          },
          "H02": {
            "first_gain": 0.171875,
            "rank_gain": 0.3203125
          },
          "H03": {
            "first_gain": 0.078125,
            "rank_gain": 0.1953125
          },
          "M10_S_NEW_QB_HHE": {
            "first_gain": -0.0390625,
            "rank_gain": -0.015625
          },
          "M11_S_OLD_SLD_HHE": {
            "first_gain": 0.0234375,
            "rank_gain": 0.0
          },
          "M12_S_NEW_SLD_HHE": {
            "first_gain": 0.0703125,
            "rank_gain": 0.0546875
          },
          "M13_EXPERT_TRIPLE": {
            "first_gain": 0.0,
            "rank_gain": -0.0234375
          },
          "M1_RRR": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M2_SSS": {
            "first_gain": 0.046875,
            "rank_gain": 0.2109375
          },
          "M3_D0_3": {
            "first_gain": -0.0625,
            "rank_gain": -0.0859375
          },
          "M4_ABC": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M5_S_OLD_D0_A": {
            "first_gain": 0.0,
            "rank_gain": 0.0234375
          },
          "M6_S_NEW_D0_A": {
            "first_gain": 0.015625,
            "rank_gain": -0.0546875
          },
          "M7_S_OLD_SLD_QB": {
            "first_gain": 0.046875,
            "rank_gain": 0.015625
          },
          "M8_S_NEW_SLD_QB": {
            "first_gain": 0.046875,
            "rank_gain": -0.0234375
          },
          "M9_S_OLD_QB_HHE": {
            "first_gain": -0.09375,
            "rank_gain": -0.0859375
          },
          "X01": {
            "first_gain": -0.1171875,
            "rank_gain": -0.1640625
          },
          "X02": {
            "first_gain": -0.015625,
            "rank_gain": -0.046875
          },
          "X03": {
            "first_gain": -0.078125,
            "rank_gain": -0.1328125
          },
          "X04": {
            "first_gain": -0.09375,
            "rank_gain": -0.1328125
          },
          "X05": {
            "first_gain": -0.015625,
            "rank_gain": -0.0078125
          },
          "X06": {
            "first_gain": 0.03125,
            "rank_gain": 0.03125
          },
          "X07": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "X08": {
            "first_gain": -0.046875,
            "rank_gain": -0.046875
          },
          "X09": {
            "first_gain": -0.03125,
            "rank_gain": -0.0234375
          }
        },
        "worst_table_first": -0.1171875,
        "worst_table_rank": -0.1640625
      },
      "P": {
        "all_point_guards": false,
        "family_rank_gain": [
          0.04807692307692308,
          0.06336805555555555,
          1.1588541666666667
        ],
        "first_violations": [
          "X01"
        ],
        "overall_rank_gain": 0.291015625,
        "point_guards": {
          "families": true,
          "overall": true,
          "table_first": false,
          "table_rank": true
        },
        "rank_violations": [],
        "tables": {
          "D01": {
            "first_gain": 0.453125,
            "rank_gain": 0.5078125
          },
          "D02": {
            "first_gain": 0.6640625,
            "rank_gain": 1.0625
          },
          "D03": {
            "first_gain": 0.7109375,
            "rank_gain": 1.4375
          },
          "H01": {
            "first_gain": 0.421875,
            "rank_gain": 0.90625
          },
          "H02": {
            "first_gain": 0.6953125,
            "rank_gain": 1.3046875
          },
          "H03": {
            "first_gain": 0.734375,
            "rank_gain": 1.734375
          },
          "M10_S_NEW_QB_HHE": {
            "first_gain": 0.1015625,
            "rank_gain": 0.1328125
          },
          "M11_S_OLD_SLD_HHE": {
            "first_gain": 0.0859375,
            "rank_gain": 0.09375
          },
          "M12_S_NEW_SLD_HHE": {
            "first_gain": 0.15625,
            "rank_gain": 0.1953125
          },
          "M13_EXPERT_TRIPLE": {
            "first_gain": 0.0625,
            "rank_gain": 0.0703125
          },
          "M1_RRR": {
            "first_gain": 0.0,
            "rank_gain": 0.0
          },
          "M2_SSS": {
            "first_gain": 0.0078125,
            "rank_gain": 0.09375
          },
          "M3_D0_3": {
            "first_gain": -0.0390625,
            "rank_gain": -0.0546875
          },
          "M4_ABC": {
            "first_gain": 0.0078125,
            "rank_gain": 0.0078125
          },
          "M5_S_OLD_D0_A": {
            "first_gain": 0.046875,
            "rank_gain": 0.0234375
          },
          "M6_S_NEW_D0_A": {
            "first_gain": 0.0390625,
            "rank_gain": 0.015625
          },
          "M7_S_OLD_SLD_QB": {
            "first_gain": -0.0078125,
            "rank_gain": -0.078125
          },
          "M8_S_NEW_SLD_QB": {
            "first_gain": 0.03125,
            "rank_gain": 0.046875
          },
          "M9_S_OLD_QB_HHE": {
            "first_gain": 0.0390625,
            "rank_gain": 0.078125
          },
          "X01": {
            "first_gain": -0.1015625,
            "rank_gain": -0.125
          },
          "X02": {
            "first_gain": 0.0859375,
            "rank_gain": 0.0859375
          },
          "X03": {
            "first_gain": 0.0078125,
            "rank_gain": 0.0234375
          },
          "X04": {
            "first_gain": -0.0234375,
            "rank_gain": -0.03125
          },
          "X05": {
            "first_gain": 0.0859375,
            "rank_gain": 0.125
          },
          "X06": {
            "first_gain": 0.0703125,
            "rank_gain": 0.1328125
          },
          "X07": {
            "first_gain": 0.0703125,
            "rank_gain": 0.109375
          },
          "X08": {
            "first_gain": 0.0859375,
            "rank_gain": 0.15625
          },
          "X09": {
            "first_gain": 0.015625,
            "rank_gain": 0.09375
          }
        },
        "worst_table_first": -0.1015625,
        "worst_table_rank": -0.125
      }
    }
  },
  "confirmation_games": 0,
  "confirmation_status": "NOT_PLANNED",
  "default_model": "F21",
  "first_loss_repeat_counts": {
    "C": {
      "H": {
        "D01": 0,
        "D02": 0,
        "D03": 0,
        "H01": 1,
        "H02": 1,
        "H03": 1,
        "M10_S_NEW_QB_HHE": 1,
        "M11_S_OLD_SLD_HHE": 1,
        "M12_S_NEW_SLD_HHE": 0,
        "M13_EXPERT_TRIPLE": 1,
        "M1_RRR": 0,
        "M2_SSS": 0,
        "M3_D0_3": 1,
        "M4_ABC": 0,
        "M5_S_OLD_D0_A": 0,
        "M6_S_NEW_D0_A": 0,
        "M7_S_OLD_SLD_QB": 0,
        "M8_S_NEW_SLD_QB": 0,
        "M9_S_OLD_QB_HHE": 0,
        "X01": 3,
        "X02": 1,
        "X03": 3,
        "X04": 1,
        "X05": 2,
        "X06": 0,
        "X07": 0,
        "X08": 3,
        "X09": 0
      },
      "P": {
        "D01": 0,
        "D02": 0,
        "D03": 0,
        "H01": 0,
        "H02": 0,
        "H03": 0,
        "M10_S_NEW_QB_HHE": 0,
        "M11_S_OLD_SLD_HHE": 0,
        "M12_S_NEW_SLD_HHE": 0,
        "M13_EXPERT_TRIPLE": 0,
        "M1_RRR": 0,
        "M2_SSS": 0,
        "M3_D0_3": 0,
        "M4_ABC": 0,
        "M5_S_OLD_D0_A": 0,
        "M6_S_NEW_D0_A": 0,
        "M7_S_OLD_SLD_QB": 0,
        "M8_S_NEW_SLD_QB": 0,
        "M9_S_OLD_QB_HHE": 0,
        "X01": 2,
        "X02": 0,
        "X03": 0,
        "X04": 0,
        "X05": 0,
        "X06": 0,
        "X07": 0,
        "X08": 0,
        "X09": 0
      }
    },
    "K": {
      "H": {
        "D01": 0,
        "D02": 0,
        "D03": 0,
        "H01": 0,
        "H02": 0,
        "H03": 1,
        "M10_S_NEW_QB_HHE": 0,
        "M11_S_OLD_SLD_HHE": 0,
        "M12_S_NEW_SLD_HHE": 0,
        "M13_EXPERT_TRIPLE": 0,
        "M1_RRR": 0,
        "M2_SSS": 0,
        "M3_D0_3": 1,
        "M4_ABC": 0,
        "M5_S_OLD_D0_A": 0,
        "M6_S_NEW_D0_A": 0,
        "M7_S_OLD_SLD_QB": 0,
        "M8_S_NEW_SLD_QB": 0,
        "M9_S_OLD_QB_HHE": 2,
        "X01": 3,
        "X02": 0,
        "X03": 1,
        "X04": 2,
        "X05": 0,
        "X06": 0,
        "X07": 0,
        "X08": 2,
        "X09": 0
      },
      "P": {
        "D01": 0,
        "D02": 0,
        "D03": 0,
        "H01": 0,
        "H02": 0,
        "H03": 0,
        "M10_S_NEW_QB_HHE": 0,
        "M11_S_OLD_SLD_HHE": 0,
        "M12_S_NEW_SLD_HHE": 0,
        "M13_EXPERT_TRIPLE": 0,
        "M1_RRR": 0,
        "M2_SSS": 0,
        "M3_D0_3": 0,
        "M4_ABC": 0,
        "M5_S_OLD_D0_A": 0,
        "M6_S_NEW_D0_A": 0,
        "M7_S_OLD_SLD_QB": 0,
        "M8_S_NEW_SLD_QB": 1,
        "M9_S_OLD_QB_HHE": 0,
        "X01": 3,
        "X02": 0,
        "X03": 0,
        "X04": 0,
        "X05": 0,
        "X06": 0,
        "X07": 0,
        "X08": 0,
        "X09": 0
      }
    }
  },
  "formal_samples": 1572864,
  "formal_updates": 768,
  "learning_evidence_status": "EXPLORATORY_COMPLETE",
  "method": {
    "X9_first_K_minus_C": {
      "descriptive_95_ci": [
        -0.020543981481481486,
        0.02749565972222212
      ],
      "overall": 0.0031828703703703676,
      "per_repeat": [
        -0.0034722222222222233,
        0.00954861111111111,
        0.0034722222222222203
      ]
    },
    "bootstrap_count": 10000,
    "bootstrap_seed": 41041,
    "confirmation_status": "NOT_PLANNED",
    "groups": {
      "M13": {
        "first": {
          "descriptive_95_ci": [
            -0.07151442307692307,
            -0.005809294871794872
          ],
          "overall": -0.039463141025641024,
          "per_repeat": [
            -0.05949519230769231,
            -0.045072115384615384,
            -0.013822115384615386
          ]
        },
        "rank": {
          "descriptive_95_ci": [
            -0.09235276442307694,
            -0.009014423076923078
          ],
          "overall": -0.05228365384615385,
          "per_repeat": [
            -0.07271634615384616,
            -0.06370192307692307,
            -0.020432692307692308
          ]
        }
      },
      "POOL6": {
        "first": {
          "descriptive_95_ci": [
            -0.0859375,
            0.10590277777777779
          ],
          "overall": 0.009982638888888888,
          "per_repeat": [
            -0.09244791666666667,
            0.01171875,
            0.11067708333333334
          ]
        },
        "rank": {
          "descriptive_95_ci": [
            -0.1484700520833333,
            0.2526041666666667
          ],
          "overall": 0.03862847222222223,
          "per_repeat": [
            -0.16015625,
            0.013020833333333332,
            0.2630208333333333
          ]
        }
      },
      "X9": {
        "first": {
          "descriptive_95_ci": [
            -0.020543981481481486,
            0.02749565972222212
          ],
          "overall": 0.0031828703703703676,
          "per_repeat": [
            -0.0034722222222222233,
            0.00954861111111111,
            0.0034722222222222203
          ]
        },
        "rank": {
          "descriptive_95_ci": [
            -0.035590277777777776,
            0.03674768518518518
          ],
          "overall": 0.0002893518518518514,
          "per_repeat": [
            -0.004340277777777776,
            0.019097222222222224,
            -0.013888888888888892
          ]
        }
      }
    },
    "overall_rank_K_minus_C": {
      "descriptive_95_ci": [
        -0.07031249999999999,
        0.041015625
      ],
      "overall": -0.015904017857142853,
      "per_repeat": [
        -0.06947544642857142,
        -0.020647321428571428,
        0.04241071428571429
      ]
    },
    "promotion_status": "NOT_AUTHORIZED",
    "scope": "EXPLORATORY_PAIRED_METHOD_COMPARISON"
  },
  "pilot_samples": 196608,
  "pilot_updates": 96,
  "promotion_status": "NOT_AUTHORIZED",
  "protocol": "stage_f45_audit_repair_and_ck_pairing_v1",
  "recommendation_role": "H",
  "status": "PASS",
  "trace_counts": {
    "causal_claim": false,
    "extra_shadow_forward_batches": 7168,
    "extra_shadow_state_model_evaluations": 327628,
    "games": 1024,
    "sampled_states": 46804,
    "status": "PASS"
  },
  "wall_seconds": 1019.1446874141693
}
