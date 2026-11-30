terraform {
  backend "s3" {
    bucket       = "ceiba-tfstate-gjn01"
    key          = "ceiba/terraform.tfstate"
    region       = "us-east-2"
    use_lockfile = true
  }
}