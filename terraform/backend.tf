terraform {
  backend "gcs" {
    bucket = "experiment-476518-tfstate" # created by ./bootstrap
    prefix = "vpn"
  }
}
