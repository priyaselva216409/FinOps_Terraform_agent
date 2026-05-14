provider "aws" {
  region = "us-east-1"
}

resource "aws_instance" "web_server" {
  ami           = "ami-12345678"
  instance_type = "t3.large"

  tags = {
    Name = "finops-demo-instance"
  }
}