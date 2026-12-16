export interface Account {
  account_id: string;
  node_type: string;
  first_seen: number;
  last_seen: number;
  community_id?: string;
  account_risk?: number;
  reason_codes?: string[];
  risk_category?: 'HIGH' | 'MEDIUM' | 'LOW';
  in_degree?: number;
  out_degree?: number;
  fan_in?: number;
  fan_out?: number;
  two_hop_reach?: number;
  in_amount?: number;
  out_amount?: number;
  turnover_ratio?: number;
  pagerank?: number;
  betweenness?: number;
}

export interface Transaction {
  transaction_id: string;
  source_account: string;
  dest_account: string;
  event_time: number;
  amount: number;
  tx_type: string;
  label_fraud?: boolean;
}

export interface Community {
  community_id: string;
  size: number;
  risk_score: number;
  reason_codes: string[];
}

export interface GraphNode {
  id: string;
  label: string;
  data: Account;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  data: Transaction;
}

export interface AlgorithmResult {
  name: string;
  score: number;
  threshold: number;
  status: 'flagged' | 'safe';
  timestamp: number;
  reason?: string;
}

export interface UserProfile {
  account: Account;
  transactions: Transaction[];
  algorithm_results: AlgorithmResult[];
  community?: Community;
  related_accounts: Account[];
}
